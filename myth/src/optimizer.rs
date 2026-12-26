//! Optimizer: makes a checked tree smaller, without changing what it does.
//!
//! It works out what can be known before the program runs (``2 * 3`` is always
//! ``6``), fills in each PANDORA with its value, and leaves out what can never
//! run. Something that would go wrong is left as it is, so that the program
//! still stops at that line with a good explanation.

use std::collections::{HashMap, HashSet};

use crate::checker::{QuestInfo, Symbol};
use crate::nodes::*;
use crate::text::decimal;
use crate::types::*;

/// A value that is known before the program runs
#[derive(Clone, PartialEq, PartialOrd)]
enum Value {
    Gold(i64),
    Silver(f64),
    Song(Name),
    Fate(bool),
}

struct Optimizer<'a> {
    tree: &'a mut Tree,
    types: &'a Types,
    symbols: &'a [Symbol],
    /// Each PANDORA with its value
    constants: HashMap<Sym, Value>,
    /// Values worked out
    known: i64,
    /// Statements that can never run
    dead: usize,
}

/// Improve the tree in place, and return what was done as text.
pub fn optimize(tree: &mut Tree, program: &mut Program, types: &Types, symbols: &[Symbol], quests: &[QuestInfo]) -> String {
    let mut optimizer = Optimizer { tree, types, symbols, constants: HashMap::new(), known: 0, dead: 0 };
    // In this order, so that a PANDORA comes before everything that uses it
    for part in [&mut program.globals, &mut program.chests, &mut program.quests] {
        optimizer.improve_list(part);
    }
    program.body.iter_mut().for_each(|body| optimizer.improve_list(body));
    optimizer.leave_out_filled_in(&mut program.globals);
    let (known, dead) = (optimizer.known, optimizer.dead);

    let used = used_quests(tree, program, quests);
    let all = program.quests.len();
    program.quests.retain(|quest| used.contains(quest));

    let mut done = vec![];
    for (number, thing, what) in [(known as usize, "value", "worked out"), (dead, "statement", "that can never run left out"),
        (all - program.quests.len(), "unused QUEST", "left out")] {
        if number > 0 {
            done.push(format!("{number} {thing}{} {what}", if number == 1 { "" } else { "s" }));
        }
    }
    if done.is_empty() { "nothing to improve".into() } else { done.join(", ") }
}

impl Optimizer<'_> {
    /// Put something better in the place of each node.
    fn improve_list(&mut self, items: &mut Vec<Id>) {
        let mut found = vec![];
        let count = items.len();
        for (i, item) in items.drain(..).enumerate() {
            self.improve(item, &mut found);
            if found.last().is_some_and(|&last| matches!(self.tree[last].kind, Kind::Jump(_) | Kind::Bestow { .. })) {
                self.dead += count - i - 1;
                break;
            }
        }
        *items = found;
    }

    /// Improve what is inside a node first, and then add it or what takes its
    /// place to ``out``.
    fn improve(&mut self, id: Id, out: &mut Vec<Id>) {
        let mut kind = std::mem::replace(&mut self.tree[id].kind, Kind::Nothing);
        change_lists(&mut kind, &mut |list| self.improve_list(list));
        let mut value = None;
        let mut instead = None;
        match &mut kind {
            Kind::Trial { branches, verdict } => {
                self.trial(branches, verdict);
                if branches.is_empty() {
                    instead = Some(verdict.take().unwrap_or_default());
                }
            }
            Kind::Prophecy { condition, .. } if self.value_of(*condition) == Some(Value::Fate(false)) => {
                self.dead += 1;
                instead = Some(vec![]);
            }
            Kind::Declare { vars } => {
                self.leave_out_filled_in(vars);
                if vars.is_empty() {
                    instead = Some(vec![]);
                }
            }
            Kind::Var { constant: true, init: Some(init), symbol: Some(symbol), .. } if self.symbols[*symbol].ty.is_primitive() => {
                if let Some(value) = self.value_of(*init) {
                    self.constants.insert(*symbol, value);
                }
            }
            Kind::Name { symbol: Some(symbol), .. } => value = self.constants.get(symbol).cloned(),
            Kind::Unary { op, operand } => {
                value = match self.value_of(*operand) {
                    Some(Value::Fate(value)) if *op == Op::Not => Some(Value::Fate(!value)),
                    Some(Value::Gold(value)) => value.checked_neg().map(Value::Gold),
                    Some(Value::Silver(value)) => Some(Value::Silver(-value)),
                    _ => None,
                };
                if value.is_some() && matches!(self.tree[*operand].kind, Kind::Num(_)) {
                    self.known -= 1; // -5 is only how you write it
                }
            }
            Kind::Binary { op: op @ (Op::And | Op::Or), left, right } => {
                if let Some(Value::Fate(known)) = self.value_of(*left) {
                    // Either the left side decides it, or only the right one does
                    self.known += 1;
                    instead = Some(vec![if known == (*op == Op::Or) { *left } else { *right }]);
                }
            }
            Kind::Binary { op, left, right } => {
                if let (Some(left), Some(right)) = (self.value_of(*left), self.value_of(*right)) {
                    value = calculate(*op, left, right);
                }
            }
            Kind::Convert { value: from } => value = self.convert(*from, self.tree.ty(id)),
            Kind::Call { name, args, target: None, callee: None } => value = match &**name {
                "ORACLE" => {
                    let is_simple = matches!(self.tree[args[0]].kind, Kind::Name { .. } | Kind::Text(_) | Kind::Num(_) | Kind::Bool(_));
                    is_simple.then(|| Value::Song(self.types.name(self.tree.ty(args[0])).into()))
                }
                "MEASURE" => match self.value_of(args[0]) {
                    Some(Value::Song(text)) => Some(Value::Gold(text.chars().count() as i64)),
                    _ => None,
                },
                name if primitive(name).is_some() => self.convert(args[0], self.tree.ty(id)),
                _ => None,
            },
            _ => {}
        }
        if let Some(value) = value {
            self.known += 1;
            kind = match value {
                Value::Gold(value) => Kind::Num(value.to_string().into()),
                Value::Silver(value) => Kind::Num(decimal(value).into()),
                Value::Song(value) => Kind::Text(value),
                Value::Fate(value) => Kind::Bool(value),
            };
        }
        self.tree[id].kind = kind;
        match instead {
            Some(better) => out.extend(better),
            None => out.push(id),
        }
    }

    fn trial(&mut self, branches: &mut Vec<(Id, Block)>, verdict: &mut Option<Block>) {
        let mut kept = vec![];
        let mut rest = std::mem::take(branches).into_iter();
        while let Some((test, body)) = rest.next() {
            match self.value_of(test) {
                Some(Value::Fate(true)) => {
                    // Always BLESSED, so nothing after this one is ever tried
                    self.dead += rest.map(|(_, body)| body.len()).sum::<usize>() + verdict.as_ref().map_or(0, Vec::len);
                    *verdict = Some(body);
                    break;
                }
                Some(_) => self.dead += body.len(),
                None => kept.push((test, body)),
            }
        }
        *branches = kept;
    }

    /// Leave out each PANDORA that is nowhere any more.
    fn leave_out_filled_in(&self, vars: &mut Vec<Id>) {
        vars.retain(|var| !matches!(self.tree[*var].kind, Kind::Var { symbol: Some(symbol), .. } if self.constants.contains_key(&symbol)));
    }

    /// What a node always is, or None when only the program can tell
    fn value_of(&self, id: Id) -> Option<Value> {
        let node = &self.tree[id];
        match &node.kind {
            Kind::Num(text) if node.ty == GOLD => text.parse().ok().map(Value::Gold),
            Kind::Num(text) => text.parse().ok().map(Value::Silver),
            Kind::Text(text) => Some(Value::Song(text.clone())),
            Kind::Bool(value) => Some(Value::Fate(*value)),
            _ => None,
        }
    }

    fn convert(&self, from: Id, wanted: Type) -> Option<Value> {
        let value = self.value_of(from)?;
        if self.tree.ty(from) == wanted {
            return Some(value);
        }
        match (value, wanted) {
            (Value::Gold(value), SONG) => Some(Value::Song(value.to_string().into())),
            (Value::Fate(value), SONG) => Some(Value::Song(if value { "BLESSED" } else { "CURSED" }.into())),
            (Value::Gold(value), SILVER) => Some(Value::Silver(value as f64)),
            (Value::Silver(value), GOLD) if value.abs() < 2f64.powi(63) => Some(Value::Gold(value as i64)),
            _ => None,
        }
    }
}

/// The same answer as the program would get, or None when that stops it
fn calculate(op: Op, a: Value, b: Value) -> Option<Value> {
    if !op.is_math() {
        return Some(Value::Fate(match op {
            Op::Eq => a == b,
            Op::Ne => a != b,
            Op::Lt => a < b,
            Op::Gt => a > b,
            Op::Lte => a <= b,
            _ => a >= b,
        }));
    }
    match (a, b) {
        (Value::Song(a), Value::Song(b)) => Some(Value::Song(format!("{a}{b}").into())),
        (Value::Gold(a), Value::Gold(b)) => match op {
            Op::Add => a.checked_add(b),
            Op::Sub => a.checked_sub(b),
            Op::Mul => a.checked_mul(b),
            Op::Div => a.checked_div(b),
            // The smallest GOLD % -1 stops, because its / does
            Op::Mod => a.checked_div(b).map(|_| a.wrapping_rem(b)),
            _ => power(a, b),
        }.map(Value::Gold),
        (Value::Silver(a), Value::Silver(b)) => {
            let value = match op {
                Op::Add => a + b,
                Op::Sub => a - b,
                Op::Mul => a * b,
                Op::Div if b != 0.0 => a / b,
                Op::Mod if b != 0.0 && (a / b).is_finite() => a - ((a / b).trunc() + 0.0) * b,
                // Browsers may round the last digit of a power in their own way
                _ => return None,
            };
            value.is_finite().then_some(Value::Silver(value))
        }
        _ => None,
    }
}

fn power(a: i64, b: i64) -> Option<i64> {
    match a {
        _ if b < 0 => None,
        1 => Some(1),
        0 => Some(i64::from(b == 0)),
        -1 => Some(if b % 2 == 0 { 1 } else { -1 }),
        _ => a.checked_pow(u32::try_from(b).ok()?),
    }
}

/// The QUESTs that can run at all, starting from OLYMPUS
fn used_quests(tree: &Tree, program: &Program, quests: &[QuestInfo]) -> HashSet<Id> {
    let mut used = HashSet::new();
    let mut waiting: Vec<Id> = [&program.globals, &program.chests].into_iter().chain(&program.body).flatten().copied().collect();
    while !waiting.is_empty() {
        let mut found = vec![];
        for id in tree.walk(std::mem::take(&mut waiting)) {
            // It is called here, or put in a variable that can call it later
            if let Kind::Call { target: Some(quest), .. } | Kind::Name { quest: Some(quest), .. } = tree[id].kind {
                found.push(quests[quest].node);
            }
        }
        for quest in found {
            if used.insert(quest) {
                waiting.extend(tree.blocks(quest).into_iter().flatten());
            }
        }
    }
    used
}
