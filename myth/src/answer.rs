//! The way in and out of the compiler: a list of texts goes in, and JSON comes
//! out, followed by the program itself.

use crate::compiler::{check, compile, format, Output, Project};
use crate::errors::MythError;
use crate::lexer::Token;
use crate::nodes::Name;
use crate::runtime::{Settings, MEMORY_SIZE};
use crate::text::{json, json_list};
use crate::wasm::PAGE;

/// ``asked`` starts with what to do: compile, check or format, and "compile plain"
/// or "compile stressed" for the tests. Then come how
/// much memory the program can use, the name and the text of the main file, and
/// the name and text of each other one.
pub fn answer(asked: &[String], clock: fn() -> f64) -> (String, Vec<u8>) {
    let [command, memory, name, source, others @ ..] = asked else {
        return (r#"{"problem":"Nothing to compile"}"#.into(), vec![]);
    };
    if command == "format" {
        let (text, errors) = match format(name, source) {
            Ok(text) => (json(&text), vec![]),
            Err(errors) => ("null".into(), errors),
        };
        return (format!("{{\"text\":{text},\"errors\":{}}}", errors_json(&errors)), vec![]);
    }
    let files: Vec<(Name, String)> = others.chunks_exact(2).map(|pair| (Name::from(&*pair[0]), pair[1].clone())).collect();
    let project = Project { name: Name::from(&**name), source, files: &files, clock };
    if command == "check" {
        let out = check(&project);
        return (format!("{{{}}}", found(&out)), vec![]);
    }
    let settings = Settings {
        memory: memory.parse().unwrap_or(MEMORY_SIZE).clamp(32 * PAGE, MEMORY_SIZE),
        optimize: command == "compile",
        stress: command == "compile stressed",
    };
    let out = compile(&project, settings);
    let steps = out.steps.iter().map(|step| format!("{{\"name\":{},\"detail\":{},\"milliseconds\":{:.4},\"success\":{}}}",
        json(step.name), json(&step.detail), step.milliseconds, step.success));
    let wat = if out.wasm.is_empty() { "null".into() } else { json(&out.wat) };
    let answer = format!("{{{},\"files\":{},\"steps\":{},\"tokens\":{},\"wat\":{wat}}}", found(&out),
        json_list(out.files.iter().map(|file| json(file))), json_list(steps), json_list(out.tokens.iter().map(token_json)));
    (answer, out.wasm)
}

/// The part of an answer about what is wrong
fn found(out: &Output) -> String {
    format!("\"errors\":{},\"warnings\":{},\"missing\":{}", errors_json(&out.errors), errors_json(&out.warnings),
        json_list(out.missing.iter().map(|file| json(file))))
}

fn errors_json(errors: &[MythError]) -> String {
    json_list(errors.iter().map(|error| format!("{{\"code\":\"{}\",\"file\":{},\"line\":{},\"char_line\":{},\"message\":{}}}",
        error.code.name(), json(&error.file), error.line, error.col, json(&error.message))))
}

fn token_json(token: &Token) -> String {
    format!("{{\"type\":\"{}\",\"value\":{},\"description\":\"{}\",\"lineno\":{},\"char_line\":{}}}",
        token.kind.name(), json(&token.value), token.kind.description(), token.line, token.col)
}
