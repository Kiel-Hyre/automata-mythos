//! WebAssembly output: holds a module as plain lists and writes it either as
//! the binary format (.wasm, what browsers and Node run) or the text format
//! (.wat, for people).
//!
//! An instruction is its name with what comes after it, like ``i32.const 4``
//! or ``br_if $stop``. Functions, globals, locals and labels are used by name.
//! The binary format only knows numbers, so names are looked up when the module
//! is encoded.

use std::collections::{HashMap, HashSet};
use std::rc::Rc;

use crate::nodes::Name;
use crate::text::decimal;
use crate::types::Wasm;

pub const PAGE: u32 = 65536;

/// Instructions without anything after them
const PLAIN: [(&str, u8); 70] = [
    ("unreachable", 0x00), ("else", 0x05), ("end", 0x0B), ("return", 0x0F), ("drop", 0x1A), ("select", 0x1B),
    ("i32.eqz", 0x45), ("i32.eq", 0x46), ("i32.ne", 0x47), ("i32.lt_s", 0x48), ("i32.lt_u", 0x49),
    ("i32.gt_s", 0x4A), ("i32.gt_u", 0x4B), ("i32.le_s", 0x4C), ("i32.le_u", 0x4D), ("i32.ge_s", 0x4E), ("i32.ge_u", 0x4F),
    ("i64.eqz", 0x50), ("i64.eq", 0x51), ("i64.ne", 0x52), ("i64.lt_s", 0x53), ("i64.lt_u", 0x54),
    ("i64.gt_s", 0x55), ("i64.gt_u", 0x56), ("i64.le_s", 0x57), ("i64.le_u", 0x58), ("i64.ge_s", 0x59), ("i64.ge_u", 0x5A),
    ("f64.eq", 0x61), ("f64.ne", 0x62), ("f64.lt", 0x63), ("f64.gt", 0x64), ("f64.le", 0x65), ("f64.ge", 0x66),
    ("i32.add", 0x6A), ("i32.sub", 0x6B), ("i32.mul", 0x6C), ("i32.and", 0x71), ("i32.or", 0x72),
    ("i32.shl", 0x74), ("i32.shr_u", 0x76),
    ("i64.add", 0x7C), ("i64.sub", 0x7D), ("i64.mul", 0x7E), ("i64.div_s", 0x7F), ("i64.div_u", 0x80),
    ("i64.rem_s", 0x81), ("i64.rem_u", 0x82), ("i64.and", 0x83), ("i64.or", 0x84), ("i64.xor", 0x85), ("i64.shr_u", 0x88),
    ("f64.abs", 0x99), ("f64.neg", 0x9A), ("f64.ceil", 0x9B), ("f64.floor", 0x9C), ("f64.trunc", 0x9D),
    ("f64.nearest", 0x9E), ("f64.sqrt", 0x9F), ("f64.add", 0xA0), ("f64.sub", 0xA1), ("f64.mul", 0xA2), ("f64.div", 0xA3),
    ("f64.min", 0xA4), ("f64.max", 0xA5), ("f64.copysign", 0xA6),
    ("i32.wrap_i64", 0xA7), ("i64.extend_i32_u", 0xAD), ("i64.trunc_f64_s", 0xB0), ("f64.convert_i64_s", 0xB9),
];
/// With how the address is aligned: to 1, 4 or 8 bytes
const LOADS: [(&str, u8, u8); 8] = [
    ("i32.load", 0x28, 2), ("i64.load", 0x29, 3), ("f64.load", 0x2B, 3), ("i32.load8_u", 0x2D, 0),
    ("i32.store", 0x36, 2), ("i64.store", 0x37, 3), ("f64.store", 0x39, 3), ("i32.store8", 0x3A, 0),
];
const MEMORY: [(&str, &[u8]); 4] = [
    ("memory.size", &[0x3F, 0]), ("memory.grow", &[0x40, 0]),
    ("memory.copy", &[0xFC, 0x0A, 0, 0]), ("memory.fill", &[0xFC, 0x0B, 0]),
];
const VARIABLES: [(&str, u8); 5] = [
    ("local.get", 0x20), ("local.set", 0x21), ("local.tee", 0x22), ("global.get", 0x23), ("global.set", 0x24),
];

/// What comes after the name of an instruction
#[derive(Clone, Debug, PartialEq)]
pub enum Arg {
    Nothing,
    Name(Name),
    Whole(i64),
    Decimal(f64),
    /// The label of a block, loop or if, and what it leaves on the stack
    Block(Name, Option<Wasm>),
    Signature(Signature),
}

/// Lets ``emit`` take a plain name or number
impl From<()> for Arg { fn from(_: ()) -> Arg { Arg::Nothing } }
impl From<&str> for Arg { fn from(name: &str) -> Arg { Arg::Name(name.into()) } }
impl From<&Name> for Arg { fn from(name: &Name) -> Arg { Arg::Name(name.clone()) } }
impl From<Name> for Arg { fn from(name: Name) -> Arg { Arg::Name(name) } }
impl From<i64> for Arg { fn from(value: i64) -> Arg { Arg::Whole(value) } }
impl From<u32> for Arg { fn from(value: u32) -> Arg { Arg::Whole(value.into()) } }
impl From<i32> for Arg { fn from(value: i32) -> Arg { Arg::Whole(value.into()) } }
impl From<usize> for Arg { fn from(value: usize) -> Arg { Arg::Whole(value as i64) } }
impl From<f64> for Arg { fn from(value: f64) -> Arg { Arg::Decimal(value) } }

// What browsers and Node.js can run, see "Implementation Limitations" of WebAssembly
const MAX_CODE: usize = 7_654_321;
const MAX_LOCALS: usize = 50_000;
const MAX_DATA: usize = 100_000;

/// The types that a function takes and gives back
pub type Signature = Rc<(Vec<Wasm>, Option<Wasm>)>;

#[derive(Clone, Debug)]
pub struct Instruction {
    pub op: &'static str,
    pub arg: Arg,
}

#[derive(Default, Clone)]
pub struct Function {
    pub name: Name,
    pub params: Vec<(Name, Wasm)>,
    pub result: Option<Wasm>,
    pub locals: Vec<(Name, Wasm)>,
    pub body: Vec<Instruction>,
}

impl Function {
    pub fn new(name: impl Into<Name>, params: Vec<(Name, Wasm)>, result: Option<Wasm>) -> Function {
        Function { name: name.into(), params, result, ..Function::default() }
    }

    fn signature(&self) -> Signature {
        Rc::new((self.params.iter().map(|(_, wasm)| *wasm).collect(), self.result))
    }

    /// The functions that this one calls by name
    fn calls(&self) -> impl Iterator<Item = &Name> {
        self.body.iter().filter_map(|i| match &i.arg { Arg::Name(name) if i.op == "call" => Some(name), _ => None })
    }
}

pub struct Import {
    pub module: Name,
    pub field: String,
    pub function: Function,
}

pub struct Global {
    pub name: Name,
    pub wasm: Wasm,
    pub first: Arg,
}

#[derive(Default)]
pub struct Module {
    pub imports: Vec<Import>,
    pub functions: Vec<Function>,
    pub globals: Vec<Global>,
    /// The public name and the name of a function
    pub exports: Vec<(&'static str, Name)>,
    /// An address and what is there
    pub data: Vec<(u32, Vec<u8>)>,
    /// Functions that call_indirect can choose from, by place from 1 on
    pub table: Vec<Name>,
    /// Where the memory that isn't spoken for begins
    pub start: u32,
    pub max_pages: u32,
}

fn unsigned(out: &mut Vec<u8>, mut value: u64) {
    loop {
        let byte = (value & 0x7F) as u8;
        value >>= 7;
        out.push(if value == 0 { byte } else { byte | 0x80 });
        if value == 0 {
            return;
        }
    }
}

fn signed(out: &mut Vec<u8>, mut value: i64) {
    loop {
        let byte = (value & 0x7F) as u8;
        value >>= 7;
        let done = value == if byte & 0x40 != 0 { -1 } else { 0 };
        out.push(if done { byte } else { byte | 0x80 });
        if done {
            return;
        }
    }
}

fn sized(out: &mut Vec<u8>, data: &[u8]) {
    unsigned(out, data.len() as u64);
    out.extend(data);
}

/// How many there are, and then each of them
fn vector<T>(items: impl IntoIterator<Item = T, IntoIter: ExactSizeIterator>, mut write: impl FnMut(&mut Vec<u8>, T)) -> Vec<u8> {
    let (items, mut out) = (items.into_iter(), vec![]);
    unsigned(&mut out, items.len() as u64);
    items.for_each(|item| write(&mut out, item));
    out
}

fn code_of(wasm: Wasm) -> u8 {
    match wasm { Wasm::I32 => 0x7F, Wasm::I64 => 0x7E, Wasm::F64 => 0x7C }
}

/// The numbers of everything that has a name
struct Numbers<'a> {
    functions: HashMap<&'a str, u64>,
    globals: HashMap<&'a str, u64>,
    signatures: HashMap<Signature, u64>,
    plain: HashMap<&'static str, u8>,
}

impl Module {
    /// Enough memory to begin with, at least one page is free
    fn pages(&self) -> u32 {
        self.start / PAGE + 2
    }

    /// Only keep the functions and globals that the exports need.
    pub fn leave_out_unused(&mut self) {
        let functions: HashMap<&Name, &Function> = self.imports.iter().map(|import| &import.function)
            .chain(&self.functions).map(|function| (&function.name, function)).collect();
        let mut used: HashSet<Name> = HashSet::new();
        let mut waiting: Vec<&Name> = self.exports.iter().map(|(_, name)| name).chain(&self.table).collect();
        while let Some(name) = waiting.pop() {
            if used.insert(name.clone()) {
                waiting.extend(functions[name].calls());
            }
        }
        self.imports.retain(|import| used.contains(&import.function.name));
        self.functions.retain(|function| used.contains(&function.name));
        let names: HashSet<&Name> = self.functions.iter().flat_map(|function| &function.body)
            .filter_map(|i| match &i.arg { Arg::Name(name) if i.op.starts_with("global.") => Some(name), _ => None }).collect();
        self.globals.retain(|global| names.contains(&global.name));
    }

    // Binary format

    /// The program, or what is too big in it for browsers and Node.js
    pub fn encode(&self) -> Result<Vec<u8>, String> {
        if self.data.len() > MAX_DATA {
            return Err(format!("This program has more than {MAX_DATA} texts, which is too many to run"));
        }
        let functions: Vec<&Function> = self.imports.iter().map(|import| &import.function).chain(&self.functions).collect();
        let mut signatures: Vec<Signature> = vec![];
        let mut numbers = Numbers {
            functions: functions.iter().zip(0..).map(|(function, i)| (&*function.name, i)).collect(),
            globals: self.globals.iter().zip(0..).map(|(global, i)| (&*global.name, i)).collect(),
            signatures: HashMap::new(),
            plain: PLAIN.into_iter().collect(),
        };
        let indirect = self.functions.iter().flat_map(|function| &function.body)
            .filter_map(|i| match &i.arg { Arg::Signature(signature) => Some(signature.clone()), _ => None });
        for signature in functions.iter().map(|function| function.signature()).chain(indirect) {
            numbers.signatures.entry(signature).or_insert_with_key(|signature| {
                signatures.push(signature.clone());
                signatures.len() as u64 - 1
            });
        }
        let index = |out: &mut Vec<u8>, function: &Function| unsigned(out, numbers.signatures[&function.signature()]);
        let types = |out: &mut Vec<u8>, types: &[Wasm]| {
            unsigned(out, types.len() as u64);
            out.extend(types.iter().map(|wasm| code_of(*wasm)));
        };

        let mut out = b"\0asm\x01\0\0\0".to_vec();
        let mut section = |number: u8, data: Vec<u8>| {
            out.push(number);
            sized(&mut out, &data);
        };
        section(1, vector(&signatures, |out, signature| {
            out.push(0x60);
            types(out, &signature.0);
            types(out, signature.1.as_slice());
        }));
        section(2, vector(&self.imports, |out, import| {
            sized(out, import.module.as_bytes());
            sized(out, import.field.as_bytes());
            out.push(0);
            index(out, &import.function);
        }));
        section(3, vector(&self.functions, index));
        if !self.table.is_empty() {
            section(4, vector([self.table.len() as u64 + 1], |out, size| {
                out.extend([0x70, 0]);
                unsigned(out, size);
            }));
        }
        section(5, vector([(self.pages(), self.max_pages)], |out, (first, most)| {
            out.push(1);
            unsigned(out, first.into());
            unsigned(out, most.into());
        }));
        section(6, vector(&self.globals, |out, global| {
            out.extend([code_of(global.wasm), 1]);
            constant(out, global.wasm, &global.first);
            out.push(0x0B);
        }));
        section(7, vector(std::iter::once(None).chain(self.exports.iter().map(Some)).collect::<Vec<_>>(), |out, export| {
            let Some((public, name)) = export else {
                sized(out, b"memory");
                out.extend([2, 0]);
                return;
            };
            sized(out, public.as_bytes());
            out.push(0);
            unsigned(out, numbers.functions[&**name]);
        }));
        if !self.table.is_empty() {
            section(9, vector([&self.table], |out, table| {
                out.extend([0, 0x41, 1, 0x0B]);
                out.extend(vector(table, |out, name| unsigned(out, numbers.functions[&**name])));
            }));
        }
        let mut too_big = None;
        section(10, vector(&self.functions, |out, function| {
            let code = numbers.code(function);
            if code.len() > MAX_CODE || function.locals.len() > MAX_LOCALS {
                too_big = Some(function.name.strip_prefix("$quest_").unwrap_or("OLYMPUS").to_string());
            }
            sized(out, &code);
        }));
        if let Some(name) = too_big {
            return Err(format!("{name} is too big to run. Split it up into more QUESTs"));
        }
        section(11, vector(&self.data, |out, (address, data)| {
            out.extend([0, 0x41]);
            signed(out, i64::from(*address));
            out.push(0x0B);
            sized(out, data);
        }));
        // Function names, so browser developer tools can show them
        let names = vector(&functions.iter().zip(0..).collect::<Vec<_>>(), |out, (function, i)| {
            unsigned(out, *i);
            sized(out, function.name[1..].as_bytes());
        });
        let mut section_name = vec![];
        sized(&mut section_name, b"name");
        section_name.push(1);
        sized(&mut section_name, &names);
        section(0, section_name);
        Ok(out)
    }

    // Text format

    pub fn text(&self) -> String {
        let mut out = String::from("(module\n");
        for import in &self.imports {
            let Function { name, .. } = &import.function;
            out += &format!("  (import \"{}\" \"{}\" (func {name}{}))\n", import.module, import.field, header(&import.function));
        }
        if !self.table.is_empty() {
            out += &format!("  (table {} funcref)\n", self.table.len() + 1);
        }
        out += &format!("  (memory (export \"memory\") {} {})\n", self.pages(), self.max_pages);
        for Global { name, wasm, first } in &self.globals {
            let wasm = wasm.name();
            out += &format!("  (global {name} (mut {wasm}) ({wasm}.const{}))\n", shown(first));
        }
        for (public, name) in &self.exports {
            out += &format!("  (export \"{public}\" (func {name}))\n");
        }
        if !self.table.is_empty() {
            out += &format!("  (elem (i32.const 1) {})\n", self.table.join(" "));
        }
        for (address, data) in &self.data {
            out += &format!("  (data (i32.const {address}) \"{}\")\n", escape(data));
        }
        for function in &self.functions {
            out += &format!("  (func {}{}\n", function.name, header(function));
            for (name, wasm) in &function.locals {
                out += &format!("    (local {name} {})\n", wasm.name());
            }
            let mut depth: usize = 2;
            for Instruction { op, arg } in &function.body {
                if matches!(*op, "end" | "else") {
                    depth -= 1;
                }
                // Deeper than this nobody can read it, and it would only get very long
                out.extend(std::iter::repeat_n("  ", depth.min(100)));
                out += op;
                match arg {
                    Arg::Whole(0) if is_load(op) => {}
                    Arg::Whole(offset) if is_load(op) => out += &format!(" offset={offset}"),
                    _ => out += &shown(arg),
                }
                out.push('\n');
                if matches!(*op, "block" | "loop" | "if" | "else") {
                    depth += 1;
                }
            }
            out += "  )\n";
        }
        out + ")\n"
    }
}

fn is_load(op: &str) -> bool {
    LOADS.iter().any(|(own, ..)| *own == op)
}

fn constant(out: &mut Vec<u8>, wasm: Wasm, value: &Arg) {
    match (wasm, value) {
        (Wasm::I32, Arg::Whole(value)) => {
            out.push(0x41);
            signed(out, *value);
        }
        (Wasm::I64, Arg::Whole(value)) => {
            out.push(0x42);
            signed(out, *value);
        }
        (Wasm::F64, Arg::Decimal(value)) => {
            out.push(0x44);
            out.extend(value.to_le_bytes());
        }
        _ => unreachable!("{value:?} is not {}", wasm.name()),
    }
}

impl Numbers<'_> {
    fn code(&self, function: &Function) -> Vec<u8> {
        let mut locals: HashMap<&str, u64> = HashMap::new();
        for ((name, _), i) in function.params.iter().chain(&function.locals).zip(0..) {
            locals.insert(name, i);
        }
        let mut out = vector(&function.locals, |out, (_, wasm)| out.extend([1, code_of(*wasm)]));
        let mut labels: Vec<&Name> = vec![];
        for Instruction { op, arg } in &function.body {
            if let Some(&code) = self.plain.get(op) {
                if *op == "end" {
                    labels.pop();
                }
                out.push(code);
                continue;
            }
            match (*op, arg) {
                ("block" | "loop" | "if", Arg::Block(label, result)) => {
                    labels.push(label);
                    out.push(match *op { "block" => 0x02, "loop" => 0x03, _ => 0x04 });
                    out.push(result.map_or(0x40, code_of));
                }
                ("br" | "br_if", Arg::Name(label)) => {
                    out.push(if *op == "br" { 0x0C } else { 0x0D });
                    unsigned(&mut out, labels.iter().rev().position(|other| *other == label).unwrap() as u64);
                }
                ("call", Arg::Name(name)) => {
                    out.push(0x10);
                    unsigned(&mut out, self.functions[&**name]);
                }
                ("call_indirect", Arg::Signature(signature)) => {
                    out.push(0x11);
                    unsigned(&mut out, self.signatures[signature]);
                    out.push(0);
                }
                ("i32.const", value) => constant(&mut out, Wasm::I32, value),
                ("i64.const", value) => constant(&mut out, Wasm::I64, value),
                ("f64.const", value) => constant(&mut out, Wasm::F64, value),
                (op, Arg::Name(name)) => {
                    let (_, code) = VARIABLES.iter().find(|(own, _)| *own == op).unwrap();
                    out.push(*code);
                    unsigned(&mut out, if op.starts_with("local") { locals[&**name] } else { self.globals[&**name] });
                }
                (op, arg) => {
                    if let Some((_, code, align)) = LOADS.iter().find(|(own, ..)| *own == op) {
                        out.extend([*code, *align]);
                        unsigned(&mut out, match arg { Arg::Whole(offset) => *offset as u64, _ => 0 });
                    } else {
                        out.extend(MEMORY.iter().find(|(own, _)| *own == op).unwrap().1);
                    }
                }
            }
        }
        out.push(0x0B);
        out
    }
}

/// What the text format has after the name of an instruction
fn shown(arg: &Arg) -> String {
    match arg {
        Arg::Nothing => String::new(),
        Arg::Name(name) => format!(" {name}"),
        Arg::Whole(value) => format!(" {value}"),
        Arg::Decimal(value) => format!(" {}", decimal(*value)),
        Arg::Block(label, None) => format!(" {label}"),
        Arg::Block(label, Some(wasm)) => format!(" {label} (result {})", wasm.name()),
        Arg::Signature(signature) => {
            let params: String = signature.0.iter().map(|wasm| format!(" (param {})", wasm.name())).collect();
            params + &result(signature.1)
        }
    }
}

fn header(function: &Function) -> String {
    let params: String = function.params.iter().map(|(name, wasm)| format!(" (param {name} {})", wasm.name())).collect();
    params + &result(function.result)
}

fn result(wasm: Option<Wasm>) -> String {
    wasm.map_or(String::new(), |wasm| format!(" (result {})", wasm.name()))
}

fn escape(data: &[u8]) -> String {
    data.iter().map(|&b| match b {
        b'"' | b'\\' => format!("\\{b:02x}"),
        32..127 => char::from(b).to_string(),
        _ => format!("\\{b:02x}"),
    }).collect()
}
