//! The whole compiler: source text in, WebAssembly out.
//!
//!     text -> lexer -> tokens -> parser -> tree -> checker -> typed tree
//!       -> optimizer -> smaller tree -> codegen -> module
//!
//! When a program has a SUMMON, the files it asks for go through the same steps
//! and become part of the tree before it is checked.
//!
//! Nothing here runs the program, see the folder runner for that.

use std::rc::Rc;

use crate::checker::{first_in_folder, Checker, Source};
use crate::codegen::{generate, Checked};
use crate::errors::{Code, MythError};
use crate::formatter;
use crate::lexer::{lex, Tok, Token};
use crate::library;
use crate::linter::lint;
use crate::nodes::{Name, Program, Tree};
use crate::optimizer::optimize;
use crate::parser::{file_name, parse};
use crate::runtime::Settings;
use crate::text::{closest, count, path_of, quoted};

/// One phase of the compiler, for showing what it did
pub struct Step {
    pub name: &'static str,
    pub detail: String,
    pub milliseconds: f64,
    pub success: bool,
}

#[derive(Default)]
pub struct Output {
    pub tokens: Vec<Token>,
    pub errors: Vec<MythError>,
    pub warnings: Vec<MythError>,
    pub steps: Vec<Step>,
    /// An error while running says which file it is in by its number here
    pub files: Vec<Name>,
    /// Files that the program SUMMONs but that weren't given
    pub missing: Vec<Name>,
    pub wasm: Vec<u8>,
    pub wat: String,
}

/// What to compile: a file with its name, and the other files it can SUMMON
pub struct Project<'a> {
    pub name: Name,
    pub source: &'a str,
    pub files: &'a [(Name, String)],
    /// The time in milliseconds, from any moment on
    pub clock: fn() -> f64,
}

struct Compiler<'a> {
    project: &'a Project<'a>,
    out: Output,
    started: f64,
}

/// Find errors and warnings, without making a program.
pub fn check(project: &Project) -> Output {
    run(project, None)
}

pub fn compile(project: &Project, settings: Settings) -> Output {
    run(project, Some(settings))
}

/// The tidy source, or the errors in it
pub fn format(name: &str, source: &str) -> Result<String, Vec<MythError>> {
    let file = Rc::from(name);
    let lexed = lex(source, &file);
    if !lexed.errors.is_empty() {
        return Err(lexed.errors);
    }
    parse(&mut Tree::default(), &lexed.tokens, 0, &file)?;
    Ok(formatter::format(&lexed.tokens, &lexed.comments))
}

fn run(project: &Project, settings: Option<Settings>) -> Output {
    let mut compiler = Compiler { project, out: Output::default(), started: 0.0 };
    compiler.run(settings);
    compiler.out
}

impl Compiler<'_> {
    fn begin(&mut self) {
        self.started = (self.project.clock)();
    }

    fn end(&mut self, name: &'static str, detail: String) {
        let milliseconds = (self.project.clock)() - self.started;
        let success = self.out.errors.is_empty();
        let detail = if success { detail } else { count(self.out.errors.len(), "error") };
        self.out.steps.push(Step { name, detail, milliseconds, success });
    }

    fn run(&mut self, settings: Option<Settings>) -> Option<()> {
        let project = self.project;
        let mut found: Vec<(Name, Vec<Token>)> = vec![];

        self.begin();
        let lexed = lex(project.source, &project.name);
        self.out.tokens = lexed.tokens;
        self.out.errors = lexed.errors;
        self.end("Lexer", count(self.out.tokens.len(), "token"));
        // A skipped character would only cause confusing syntax errors, so the
        // parser doesn't start when there are any errors here.
        if self.out.errors.is_empty() && !summoned(&self.out.tokens).is_empty() {
            self.begin();
            let tokens = self.out.tokens.clone();
            self.summon(&project.name, &tokens, &mut found, &mut vec![]);
            let paths: Vec<String> = found.iter().map(|(file, _)| path_of(file)).collect();
            self.end("Summoner", format!("brought in {}", paths.join(", ")));
        }
        self.stop_if_wrong()?;

        self.begin();
        found.push((project.name.clone(), self.out.tokens.clone()));
        let (mut tree, mut program, mut files) = (Tree::default(), Program::default(), vec![]);
        for (file, (name, tokens)) in found.iter().enumerate() {
            match parse(&mut tree, tokens, file, name) {
                Ok(mut part) => {
                    files.push(Source { name: name.clone(), is_library: self.is_library(name), summons: part.summons.clone() });
                    program.chests.append(&mut part.chests);
                    program.quests.append(&mut part.quests);
                    program.globals.append(&mut part.globals);
                    (program.summons, program.body) = (part.summons, part.body);
                }
                Err(mut errors) => self.out.errors.append(&mut errors),
            }
        }
        let all = [&program.chests, &program.quests, &program.globals].into_iter().chain(&program.body).flatten().copied();
        let nodes = tree.walk(all).count() + files.iter().map(|file| file.summons.len() + 1).sum::<usize>();
        self.end("Parser", format!("syntax tree with {}", count(nodes, "node")));
        self.stop_if_wrong()?;

        if settings.is_some() && program.body.is_none() {
            let (line, col) = self.out.tokens.last().map_or((1, 1), |t| (t.line, t.col + t.value.chars().count() as u32));
            let message = "The program needs an OLYMPUS |<| ... |>| block".into();
            self.out.errors.push(MythError { code: Code::Syntax, file: project.name.clone(), line, col, message });
            let step = self.out.steps.last_mut().unwrap();
            (step.success, step.detail) = (false, count(1, "error"));
            return None;
        }

        self.begin();
        // The main file first, that is the one the browser calls file 0
        self.out.files.push(project.name.clone());
        self.out.files.extend(found.iter().map(|(name, _)| name.clone()).filter(|name| *name != project.name));
        let mut checker = Checker::new(&mut tree, program, files, project.files);
        checker.check();
        self.out.errors.append(&mut checker.errors);
        let mut detail = format!("names and types fit{}", checker.made());
        if self.out.errors.is_empty() {
            self.out.warnings = lint(&checker);
            if !self.out.warnings.is_empty() {
                detail += &format!(", {}", count(self.out.warnings.len(), "warning"));
            }
        }
        let Checker { mut program, files, types, symbols, quests, .. } = checker;
        self.end("Checker", detail);
        self.stop_if_wrong()?;
        let settings = settings?;

        if settings.optimize {
            self.begin();
            let done = optimize(&mut tree, &mut program, &types, &symbols, &quests);
            self.end("Optimizer", done);
        }

        self.begin();
        let checked = Checked { tree: &mut tree, program: &program, files: &files, types: &types, symbols: &symbols, quests: &quests };
        let module = generate(checked, settings);
        match module.encode() {
            Ok(wasm) => (self.out.wasm, self.out.wat) = (wasm, module.text()),
            Err(message) => self.out.errors.push(MythError { code: Code::Semantic, file: project.name.clone(), line: 1, col: 1, message }),
        }
        self.end("Code generator", format!("{} of WebAssembly", count(self.out.wasm.len(), "byte")));
        Some(())
    }

    fn stop_if_wrong(&self) -> Option<()> {
        self.out.errors.is_empty().then_some(())
    }

    /// Only the text that comes with the compiler can do what the library can,
    /// not another file with the same name.
    fn is_library(&self, name: &Name) -> bool {
        library::source(name).is_some_and(|source| *name != self.project.name || source == self.project.source)
    }

    /// Find the tokens of every file that ``name`` needs, the ones that others
    /// need first.
    fn summon(&mut self, name: &Name, tokens: &[Token], found: &mut Vec<(Name, Vec<Token>)>, waiting: &mut Vec<Name>) {
        waiting.push(name.clone());
        let files = self.project.files;
        for text in summoned(tokens) {
            let wanted = file_name(&text.value);
            let source = library::source(&wanted).or_else(|| files.iter().find(|(name, _)| *name == wanted).map(|(_, source)| &**source));
            let message = if wanted == *name {
                "A file can't SUMMON itself".to_string()
            } else if waiting.contains(&wanted) {
                format!("{} and {} need each other. Move what both use to a third file", path_of(&wanted), path_of(name))
            } else if let Some(source) = source {
                if !found.iter().any(|(name, _)| *name == wanted) {
                    let mut lexed = lex(source, &wanted);
                    self.out.errors.append(&mut lexed.errors);
                    self.summon(&wanted, &lexed.tokens, found, waiting);
                    found.push((wanted, lexed.tokens));
                }
                continue;
            } else if let Some(file) = first_in_folder(&wanted, files) {
                format!("{} is a folder. Say which file in it, like SUMMON \"{file}\";", quoted(&wanted))
            } else {
                self.out.missing.push(wanted.clone());
                let options = files.iter().map(|(name, _)| name.to_string()).chain(library::names().map(String::from));
                let tip = closest(&wanted, options).map_or(String::new(), |close| format!(". Did you mean {}?", quoted(&close)));
                format!("There is no file named '{}'{tip}", path_of(&wanted))
            };
            self.out.errors.push(MythError { code: Code::Semantic, file: name.clone(), line: text.line, col: text.col, message });
        }
        waiting.pop();
    }
}

/// The names of files after each SUMMON at the top of a file
fn summoned(tokens: &[Token]) -> Vec<&Token> {
    tokens.windows(2).take_while(|pair| pair[0].kind != Tok::Olympus)
        .filter(|pair| pair[0].kind == Tok::Summon && pair[1].kind == Tok::Text).map(|pair| &pair[1]).collect()
}
