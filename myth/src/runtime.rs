//! The WebAssembly functions that every compiled Mythos program carries with
//! it. They are written in runtime.txt, in the WebAssembly text format with
//! one instruction per line.
//!
//! How values are kept in memory:
//!   SONG   [byte length: i32] [UTF-8 bytes]
//!   array  [item count: i32] [4 bytes for the collector] [items]
//!   CHEST  the fields, one after another. When some of them are addresses it
//!          starts like an array of those: [how many: i32] [4 bytes] [addresses]
//! A value of these types is the address of that block. Address 0 holds a
//! zero, so it reads as an empty SONG and as an empty array. For a CHEST it
//! means NONE.
//!
//! The 8 bytes in front of a block belong to the collector, see $collect.
//! First in memory come the texts of the program, then the roots, then the
//! blocks.

use crate::nodes::Name;
use crate::types::Wasm;
use crate::wasm::{Arg, Function, Import, Instruction};

const SOURCE: &str = include_str!("runtime.txt");

/// What the program needs from outside, see runner/mythos.mjs
const IMPORTS: [&str; 4] = [
    "echo (param $song i32)",
    "offer (result i32)",
    "pow (param $a f64) (param $b f64) (result f64)",
    "fail (param $code i32) (param $line i32) (param $col i32) (param $song i32)",
];

/// Numbers are written backwards from here, down to 16
pub const SCRATCH_END: u32 = 96;
/// A SONG for each of the first 128 characters, 8 bytes apart
const LETTERS: u32 = 96;
pub const DATA_START: u32 = LETTERS + 128 * 8;
/// The address of the first free run of memory is kept here
const RUNS: u32 = 8;
/// 256 MB
pub const MEMORY_SIZE: u32 = 1 << 28;
/// Room for the addresses that waiting QUESTs still use
pub const ROOTS_SIZE: u32 = 1 << 20;
/// Bytes to hand out before looking for unused ones
pub const COLLECT_EVERY: u32 = 1 << 20;

/// Reasons for calling $fail. mythos.mjs has the message for each one.
pub const DAY_TOO_SMALL: u32 = 10;
pub const NO_QUEST: u32 = 16;
const FAILURES: [(&str, u32); 17] = [
    ("DIVIDE_BY_ZERO", 1), ("OUT_OF_RANGE", 2), ("NONE_FIELD", 3), ("BAD_SIZE", 4), ("OUT_OF_MEMORY", 5),
    ("NEGATIVE_POWER", 6), ("NOT_GOLD", 7), ("NOT_SILVER", 8), ("NOT_FATE", 9), ("DAY_TOO_SMALL", DAY_TOO_SMALL),
    ("TOO_BIG", 11), ("GOLD_OVERFLOW", 12), ("SILVER_OVERFLOW", 13), ("NO_ANSWER", 14), ("TOO_DEEP", 15),
    ("NO_QUEST", NO_QUEST), ("STOPPED", 17),
];

/// How to make a program
#[derive(Clone, Copy)]
pub struct Settings {
    /// How many bytes it can use at most
    pub memory: u32,
    pub optimize: bool,
    /// Collect at every chance, and write over the memory that is given back, so
    /// that using it after that can't go unnoticed. Only for the tests.
    pub stress: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Settings { memory: MEMORY_SIZE, optimize: true, stress: false }
    }
}

/// These change the runtime for the tests, see Settings
const STRESS: [(&str, &str); 2] = [
    ("call $next_budget", "i32.const 0
        i32.mul"),
    (";; the tests write over it here", "local.get $at
        i32.const 8
        i32.add
        i32.const 170
        local.get $size
        i32.const 8
        i32.sub
        memory.fill"),
];

/// The imports, and the functions that every program has
pub fn load(settings: Settings) -> (Vec<Import>, Vec<Function>) {
    let mut functions: Vec<Function> = vec![];
    let stressed = |line: &'static str| match STRESS.iter().find(|(plain, _)| settings.stress && line.trim() == *plain) {
        Some((_, instead)) => *instead,
        None => line,
    };
    for line in SOURCE.lines().flat_map(|line| stressed(line).lines()) {
        let line = line.split(";;").next().unwrap().trim();
        if let Some(header) = line.strip_prefix("func ") {
            functions.push(read_header(header));
        } else if !line.is_empty() {
            functions.last_mut().unwrap().body.push(read_instruction(line, settings.memory));
        }
    }
    let imports = IMPORTS.iter().map(|line| {
        let mut function = read_header(line);
        let field = function.name.to_string();
        function.name = format!("${field}").into();
        Import { module: "mythos".into(), field, function }
    }).collect();
    (imports, functions)
}

fn wasm(name: &str) -> Wasm {
    match name { "i32" => Wasm::I32, "i64" => Wasm::I64, _ => Wasm::F64 }
}

/// Read ``$name (param $a i32) (result i64) (local $b f64)``.
fn read_header(line: &str) -> Function {
    let mut parts = line.split('(');
    let mut function = Function::new(parts.next().unwrap().trim(), vec![], None);
    for part in parts {
        let words: Vec<&str> = part.trim_end_matches([' ', ')']).split(' ').collect();
        match words[..] {
            ["result", result] => function.result = Some(wasm(result)),
            ["param", name, own] => function.params.push((name.into(), wasm(own))),
            ["local", name, own] => function.locals.push((name.into(), wasm(own))),
            _ => unreachable!("{line}"),
        }
    }
    function
}

fn read_instruction(line: &'static str, memory: u32) -> Instruction {
    let words: Vec<&'static str> = line.split_whitespace().collect();
    let op = words[0];
    let arg = match words[1..] {
        [] => Arg::Nothing,
        [label] if matches!(op, "block" | "loop" | "if") => Arg::Block(label.into(), None),
        [label, _, result] => Arg::Block(label.into(), Some(wasm(result.trim_end_matches(')')))),
        [value] if op == "f64.const" => Arg::Decimal(value.parse().unwrap()),
        [value] if op.ends_with(".const") => Arg::Whole(number(value, memory)),
        [name] => match name.strip_prefix("offset=") {
            Some(offset) => Arg::Whole(offset.parse().unwrap()),
            None => Arg::Name(Name::from(name)),
        },
        _ => unreachable!("{line}"),
    };
    Instruction { op, arg }
}

fn number(text: &str, memory: u32) -> i64 {
    let known = match text {
        "SCRATCH_END" => SCRATCH_END,
        "LETTERS" => LETTERS,
        "RUNS" => RUNS,
        "MEMORY_SIZE" => memory,
        "ROOTS_SIZE" => ROOTS_SIZE,
        "COLLECT_EVERY" => COLLECT_EVERY,
        _ => match FAILURES.iter().find(|(name, _)| *name == text) {
            Some((_, code)) => *code,
            None => return text.parse().unwrap(),
        },
    };
    known.into()
}
