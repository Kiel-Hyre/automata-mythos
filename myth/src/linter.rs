//! Linter: points out programs that run, but probably don't do what was meant.

use std::collections::{HashMap, HashSet};

use crate::checker::{Checker, Outside};
use crate::errors::{Code, MythError};
use crate::nodes::*;
use crate::text::{path_of, quoted};
use crate::types::*;

struct Linter<'a, 'b> {
    checker: &'a Checker<'b>,
    warnings: Vec<MythError>,
}

/// The warnings for a program that the checker found no errors in
pub fn lint(checker: &Checker) -> Vec<MythError> {
    let mut linter = Linter { checker, warnings: vec![] };
    let (main, tree, program) = (checker.main(), &*checker.tree, &checker.program);
    let parts: Vec<Id> = [&program.chests, &checker.written, &program.globals].into_iter().flatten().copied()
        .filter(|&part| tree[part].file == main).collect();
    linter.lint_names(&parts);
    linter.lint_summons();
    for id in tree.walk(parts) {
        linter.lint_node(id);
    }
    let body = program.body.as_deref().unwrap_or_default();
    linter.lint_block(body);
    for id in tree.walk(body.iter().copied()) {
        linter.lint_node(id);
    }
    linter.warnings.sort_by_key(|warning| (warning.line, warning.col));
    linter.warnings
}

impl Linter<'_, '_> {
    fn warn_at(&mut self, (line, col): (u32, u32), message: impl Into<String>) {
        let file = self.checker.files[self.checker.main()].name.clone();
        self.warnings.push(MythError { code: Code::Warning, file, line, col, message: message.into() });
    }

    fn warn(&mut self, id: Id, message: impl Into<String>) {
        self.warn_at(self.checker.tree.place(id), message);
    }

    fn lint_names(&mut self, parts: &[Id]) {
        let (checker, tree) = (self.checker, &*self.checker.tree);
        let main = checker.main();
        // In a file without OLYMPUS, the outside parts are for other files
        let shared = checker.program.body.is_none();
        for symbol in checker.seen.iter().map(|&symbol| &checker.symbols[symbol]) {
            if symbol.file != main || shared && symbol.is_global {
                continue;
            }
            let name = quoted(&symbol.name);
            if let Some(hidden) = symbol.hides.map(|hidden| &checker.symbols[hidden]) {
                let place = if hidden.file == symbol.file {
                    format!("from line {}", tree[hidden.node].line)
                } else {
                    format!("in {}", checker.path(hidden.file))
                };
                self.warn(symbol.node, format!("{name} hides the one {place}. Give one of them another name"));
            }
            // A loop that only repeats something doesn't need its name
            if symbol.reads != 0 || symbol.is_loop || symbol.name.starts_with('_') {
                continue;
            }
            if symbol.writes != 0 {
                self.warn(symbol.node, format!("{name} is given values that are never used"));
            } else {
                self.warn(symbol.node, format!("{name} is never used"));
            }
        }
        for &part in parts {
            let name = tree.name(part).unwrap();
            for file in &checker.opened[main] {
                if checker.places[name].iter().any(|(other, _): &(File, Outside)| checker.files[*other].name == *file) {
                    self.warn(part, format!("{} hides the one in {}. Give one of them another name", quoted(name), path_of(file)));
                }
            }
        }
        if shared {
            return;
        }
        for &quest in checker.written.iter().filter(|quest| tree[**quest].file == main) {
            if !checker.quests[checker.info(quest)].is_called {
                self.warn(quest, format!("{} is never called", quoted(tree.name(quest).unwrap())));
            }
        }
        for &chest in checker.program.chests.iter().filter(|chest| tree[**chest].file == main) {
            if !checker.used_chests.contains(&checker.tree_chest(chest)) {
                self.warn(chest, format!("{} is never used", quoted(tree.name(chest).unwrap())));
            }
        }
    }

    fn lint_summons(&mut self) {
        let checker = self.checker;
        let mut seen = HashSet::new();
        for summon in &checker.program.summons {
            let is_used = checker.used_files.iter()
                .any(|(user, file)| *user == checker.main() && checker.files[*file].name == summon.name);
            let path = path_of(&summon.name);
            if !seen.insert(&summon.name) {
                self.warn_at((summon.line, summon.col), format!("{path} is already summoned"));
            } else if !is_used {
                self.warn_at((summon.line, summon.col), format!("Nothing from {path} is used"));
            }
        }
    }

    fn lint_block(&mut self, block: &[Id]) {
        let tree = &*self.checker.tree;
        for pair in block.windows(2) {
            if matches!(tree[pair[0]].kind, Kind::Jump(_)) || tree.never_ends(pair[0]) {
                // BESTOW x; CHOP; is a fair way to end a HEAD
                if !matches!(tree[pair[1]].kind, Kind::Jump(Jump::Chop)) {
                    let line = tree[pair[0]].line;
                    self.warn(pair[1], format!("This can never run, because the program never gets past line {line}"));
                }
                break;
            }
        }
    }

    fn lint_node(&mut self, id: Id) {
        let tree = &*self.checker.tree;
        for block in tree.blocks(id) {
            self.lint_block(block);
        }
        match &tree[id].kind {
            Kind::ExprStatement { value } => {
                let tip = match &tree[*value].kind {
                    Kind::Call { name, .. } if &**name != "GEMINI" && &**name != "ORACLE" => return,
                    Kind::Binary { op: Op::Eq, .. } => ". Did you mean '='?",
                    _ => "",
                };
                self.warn(id, format!("This value is not used for anything{tip}"));
            }
            Kind::Assign { target, op: None, value } => {
                if let (Kind::Name { name, symbol: Some(to), .. }, Kind::Name { symbol: Some(from), .. }) = (&tree[*target].kind, &tree[*value].kind) {
                    if to == from {
                        self.warn(id, format!("This gives {} the value it already has", quoted(name)));
                    }
                }
            }
            Kind::Trial { branches, .. } => {
                for (test, body) in branches {
                    if let Kind::Bool(value) = tree[*test].kind {
                        self.warn(*test, format!("This condition is always {}", if value { "BLESSED" } else { "CURSED" }));
                    }
                    if body.is_empty() {
                        self.warn(*test, "Nothing happens when this condition is BLESSED");
                    }
                }
            }
            Kind::Chrono { body, .. } | Kind::Hermes { body, .. } if body.is_empty() => self.warn(id, "This loop is empty"),
            Kind::Prophecy { condition, body } => {
                if body.is_empty() {
                    self.warn(id, "This loop is empty");
                }
                match tree[*condition].kind {
                    Kind::Bool(false) => self.warn(*condition, "This loop never runs"),
                    Kind::Bool(true) if !tree.has_jump(body, Jump::Stop)
                        && !tree.walk(body.iter().copied()).any(|inner| matches!(tree[inner].kind, Kind::Bestow { .. })) => {
                        self.warn(*condition, "This loop never ends. Use STOP to leave it");
                    }
                    _ => {}
                }
            }
            Kind::Hydra { subject, heads, slain } => self.lint_hydra(id, tree.ty(*subject), heads, slain.is_some()),
            Kind::Index { base, index } => self.lint_index(*base, *index),
            Kind::Binary { op: Op::Div | Op::Mod, right, .. } => {
                if matches!(&tree[*right].kind, Kind::Num(text) if text.parse() == Ok(0.0)) {
                    self.warn(id, "This always divides by zero");
                }
            }
            // To SONG, it is plain to see that the decimals are dropped
            Kind::Convert { value } if tree.ty(id) == SILVER => {
                if matches!(tree[*value].kind, Kind::Binary { op: Op::Div, .. }) && tree.ty(*value) == GOLD {
                    self.warn(*value, "Both sides are GOLD, so this drops the decimals before \
                        it becomes SILVER. Use SILVER(...) on one side to keep them");
                }
            }
            _ => {}
        }
    }

    fn lint_hydra(&mut self, id: Id, subject: Type, heads: &[Id], has_slain: bool) {
        let tree = &*self.checker.tree;
        let mut seen: HashMap<String, u32> = HashMap::new();
        for &head in heads {
            let Kind::Head { value, .. } = tree[head].kind else { continue };
            let value = match &tree[value].kind {
                Kind::Num(text) => format!("number {:?}", text.parse::<f64>()),
                Kind::Text(text) => format!("text {text}"),
                Kind::Bool(value) => format!("{value}"),
                _ => continue,
            };
            if let Some(line) = seen.get(&value) {
                self.warn(head, format!("This HEAD never runs first, line {line} has the same value"));
            } else {
                seen.insert(value, tree[head].line);
            }
        }
        let covers_all = subject == FATE && seen.len() == 2;
        if !has_slain && !covers_all {
            self.warn(id, "Nothing happens when no HEAD fits. Add SLAIN to say what should");
        }
    }

    fn lint_index(&mut self, base: Id, index: Id) {
        let tree = &*self.checker.tree;
        let Some(at) = tree.constant_number(index) else { return };
        if at < 0.0 {
            self.warn(index, "There are no items below 0, so this always fails");
            return;
        }
        // An array only keeps its size as long as the name keeps its array
        let Kind::Name { name, symbol: Some(symbol), .. } = &tree[base].kind else { return };
        let symbol = &self.checker.symbols[*symbol];
        if symbol.writes != 0 {
            return;
        }
        let Kind::Var { dims, .. } = &tree[symbol.node].kind else { return };
        let size = dims.first().and_then(|size| tree.constant_number((*size)?));
        if let Some(size) = size.filter(|size| at >= *size) {
            self.warn(index, format!("{} has {size:.0} items, counted from 0, so there is no item {at:.0}", quoted(name)));
        }
    }
}
