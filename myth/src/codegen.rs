//! Code generator: turns a checked syntax tree into a WebAssembly module.
//!
//! WebAssembly is a stack machine: an instruction takes its inputs off the
//! stack and leaves its answer there. So ``a + b`` becomes: push a, push b, add.

use std::collections::{HashMap, HashSet};
use std::rc::Rc;

use crate::checker::{QuestInfo, Source, Symbol};
use crate::nodes::*;
use crate::runtime::{self, Settings, COLLECT_EVERY, DATA_START, ROOTS_SIZE, SCRATCH_END};
use crate::types::*;
use crate::wasm::{Arg, Function, Global, Import, Instruction, Module, PAGE};

/// These hand out memory, and so do the makers of CHESTs and arrays
const ALLOCATING: [&str; 9] = ["$offer", "$song_join", "$song_at", "$song_character", "$gold_to_song",
    "$silver_to_song", "$new_array", "$new_block", "$twin"];
const ALLOCATING_KINDS: [&str; 4] = ["$chest_", "$array_", "$host_", "$std."];

/// These two aren't real instructions, see add_frames
const ROOT: &str = "root";
const SAFE_POINT: &str = "safe point";

pub struct Checked<'a> {
    pub tree: &'a mut Tree,
    pub program: &'a Program,
    pub files: &'a [Source],
    pub types: &'a Types,
    pub symbols: &'a [Symbol],
    pub quests: &'a [QuestInfo],
}

/// The function that is being made
#[derive(Default)]
struct Building {
    function: Function,
    /// Temporary locals that can be used again
    free: Vec<(Name, Wasm)>,
    /// And those that can't yet, see keep
    held: Vec<(Name, Wasm)>,
    /// The locals with an address, by their place in the frame
    slots: Vec<Name>,
    /// Where STOP, SKIP and CHOP go to
    exits: Vec<(Jump, Name)>,
    file: File,
}

/// A finished function, and how many places its frame has
type Built = (Function, usize);

struct CodeGenerator<'a> {
    checked: Checked<'a>,
    module: Module,
    now: Building,
    runtime: Vec<Name>,
    symbols: HashMap<Sym, Name>,
    quests: HashMap<QuestId, Name>,
    /// How often a name was asked for, see unique
    taken: HashMap<String, usize>,
    songs: HashMap<Name, u32>,
    data_end: u32,
    /// The functions that create a type, with their names, in order
    makers: Vec<(Type, Name, Option<Built>)>,
    maker_of: HashMap<Type, usize>,
    in_table: HashMap<Name, usize>,
    label_count: usize,
    uses_library: bool,
}

pub fn generate(checked: Checked, settings: Settings) -> Module {
    let main = checked.files.len() - 1;
    let uses_library = checked.program.quests.iter().any(|&quest| checked.files[checked.tree[quest].file].is_library);
    let mut generator = CodeGenerator {
        checked, module: Module { max_pages: settings.memory / PAGE, ..Module::default() },
        now: Building { file: main, ..Building::default() }, runtime: vec![], symbols: HashMap::new(),
        quests: HashMap::new(), taken: HashMap::new(), songs: HashMap::new(), data_end: DATA_START, makers: vec![],
        maker_of: HashMap::new(), in_table: HashMap::new(), label_count: 0, uses_library,
    };
    generator.generate(main, settings);
    generator.module
}

impl CodeGenerator<'_> {
    fn generate(&mut self, main: File, settings: Settings) {
        let (imports, mut functions) = runtime::load(settings);
        self.module.imports = imports;
        self.runtime = functions.iter().map(|function| function.name.clone()).collect();
        let program = self.checked.program;

        for &var in &program.globals {
            let symbol = self.symbol_of(var);
            let ty = self.checked.symbols[symbol].ty;
            let name = self.unique(format!("$global_{}", self.name(var)));
            let wasm = self.wasm(ty);
            self.symbols.insert(symbol, name.clone());
            self.module.globals.push(Global { name, wasm, first: zero(wasm) });
        }
        for &quest in &program.quests {
            let info = self.info(quest);
            let types: Vec<String> = info.bound.iter().map(|(_, ty)| self.checked.types.name(*ty)).collect();
            let types = if types.is_empty() { String::new() } else { format!("<{}>", types.join("_")) };
            let name = self.unique(format!("$quest_{}", plain(&format!("{}{types}", self.name(quest)))));
            self.quests.insert(self.info_id(quest), name);
        }
        let mut own: Vec<Built> = program.quests.iter().map(|&quest| self.quest(quest)).collect();
        own.push(self.building(Function::new("$main", vec![], None), main, |to| {
            for &var in &program.globals {
                to.now.file = to.checked.tree[var].file;
                to.initialise(var);
            }
            to.now.file = main;
            to.block(program.body.as_deref().unwrap_or_default());
        }));

        let mut all: Vec<Built> = self.makers.iter_mut().filter_map(|(_, _, built)| built.take()).collect();
        all.append(&mut own);
        let has_frames = self.add_frames(&mut all);
        let roots = self.data_end.next_multiple_of(8);
        self.module.start = roots + if has_frames { ROOTS_SIZE } else { 0 };
        functions.push(self.mark_globals());
        functions.extend(all.into_iter().map(|(function, _)| function));
        self.module.functions = functions;
        for (name, first) in [("$roots_start", roots), ("$roots", roots), ("$heap_start", self.module.start),
            ("$heap", self.module.start), ("$free", 0), ("$limit", 0), ("$budget", if settings.stress { 0 } else { COLLECT_EVERY }), ("$queue", 0),
            ("$last_twin", 0), ("$cursor", SCRATCH_END), ("$stopped", 0)] {
            self.module.globals.push(Global { name: name.into(), wasm: Wasm::I32, first: first.into() });
        }
        self.module.globals.push(Global { name: "$scale".into(), wasm: Wasm::F64, first: 1.0.into() });
        for name in ["$call_line", "$call_col"] {
            self.module.globals.push(Global { name: name.into(), wasm: Wasm::I32, first: 0.into() });
        }
        self.module.exports = vec![("main", "$main".into()), ("alloc", "$alloc".into())];
        // The computer has to make an array for a QUEST that gives one back
        let makes_arrays = program.quests.iter().any(|&quest| {
            let reward = self.info(quest).reward;
            self.body_of(quest).is_none() && reward != SONG && self.checked.types.is_address(reward)
        });
        if makes_arrays {
            self.module.exports.extend([("array", "$new_array".into()), ("hasAddresses", "$has_addresses".into())]);
        }
        self.module.leave_out_unused();
    }

    // What the checker found out

    fn name(&self, id: Id) -> Name {
        self.checked.tree.name(id).unwrap().clone()
    }

    fn ty(&self, id: Id) -> Type {
        self.checked.tree.ty(id)
    }

    fn kind(&self, id: Id) -> Kind {
        self.checked.tree[id].kind.clone()
    }

    fn symbol_of(&self, id: Id) -> Sym {
        match self.checked.tree[id].kind {
            Kind::Var { symbol: Some(symbol), .. } | Kind::Param { symbol: Some(symbol), .. } | Kind::Name { symbol: Some(symbol), .. } => symbol,
            _ => unreachable!(),
        }
    }

    fn info_id(&self, quest: Id) -> QuestId {
        match self.checked.tree[quest].kind { Kind::Quest { info: Some(info), .. } => info, _ => unreachable!() }
    }

    fn info(&self, quest: Id) -> &QuestInfo {
        &self.checked.quests[self.info_id(quest)]
    }

    fn body_of(&self, quest: Id) -> Option<Block> {
        match &self.checked.tree[quest].kind { Kind::Quest { body, .. } => body.clone(), _ => unreachable!() }
    }

    fn wasm(&self, ty: Type) -> Wasm {
        self.checked.types.wasm(ty).unwrap()
    }

    fn is_address(&self, ty: Type) -> bool {
        self.checked.types.is_address(ty)
    }

    fn in_library(&self) -> bool {
        self.checked.files[self.now.file].is_library
    }

    /// Does this run a QUEST from the program itself?
    fn calls_quest(&self, id: Id) -> bool {
        let tree = &self.checked.tree;
        let found = tree.walk([id]).any(|part| matches!(tree[part].kind,
            Kind::Call { target: Some(_), .. } | Kind::Call { callee: Some(_), .. }));
        found
    }

    // Working with the collector, see $collect in runtime.txt

    /// Tell the collector about the address in a local, from here on.
    fn root(&mut self, name: &Name) {
        let slot = self.now.slots.iter().position(|own| own == name).unwrap_or_else(|| {
            self.now.slots.push(name.clone());
            self.now.slots.len() - 1
        });
        self.emit(ROOT, slot);
        self.emit(ROOT, name);
    }

    /// The address on the stack is still needed after these parts have run. If
    /// they run a QUEST the collector has to know, because it can't see the
    /// stack.
    fn keep(&mut self, later: &[Id]) {
        if later.iter().any(|&part| self.calls_quest(part)) {
            let temporary = self.take_temporary(Wasm::I32);
            self.now.held.push(temporary.clone()); // until the statement is done
            self.emit("local.tee", &temporary.0);
            self.root(&temporary.0);
        }
    }

    /// Let the collector run at ``start`` if the code after it uses memory.
    /// Nothing may be on the stack there.
    fn add_safe_point(&mut self, start: usize) {
        let body = &mut self.now.function.body;
        let allocates = body[start..].iter().any(|i| match &i.arg {
            Arg::Name(name) if i.op == "call" => {
                ALLOCATING.contains(&&**name) || ALLOCATING_KINDS.iter().any(|kind| name.starts_with(kind))
            }
            _ => false,
        });
        if allocates {
            body.insert(start, Instruction { op: SAFE_POINT, arg: Arg::Nothing });
        }
    }

    /// Write out ``root`` and ``safe point``, which aren't real instructions.
    ///
    /// Only a function that can be busy while the collector runs has to tell
    /// what it uses. Returns whether there are any.
    fn add_frames(&mut self, functions: &mut [Built]) -> bool {
        let mut collecting: HashSet<Name> = functions.iter()
            .filter(|(function, _)| function.body.iter().any(|i| i.op == SAFE_POINT))
            .map(|(function, _)| function.name.clone()).collect();
        // Who calls each function, to go from those to the ones that use them
        let mut callers: HashMap<Name, Vec<Name>> = HashMap::new();
        for (function, _) in functions.iter() {
            for i in &function.body {
                let called = match &i.arg {
                    Arg::Name(name) if i.op == "call" => std::slice::from_ref(name),
                    Arg::Signature(_) => &self.module.table[..],
                    _ => &[],
                };
                for name in called {
                    callers.entry(name.clone()).or_default().push(function.name.clone());
                }
            }
        }
        let mut waiting: Vec<Name> = collecting.iter().cloned().collect();
        while let Some(name) = waiting.pop() {
            for caller in callers.remove(&name).unwrap_or_default() {
                if collecting.insert(caller.clone()) {
                    waiting.push(caller);
                }
            }
        }
        let mut has_frames = false;
        for (function, slots) in functions {
            let framed = *slots > 0 && collecting.contains(&function.name);
            has_frames |= framed;
            self.now.function = Function::default();
            let leave = |to: &mut Self| if framed {
                to.emit("local.get", "$frame");
                to.emit("global.set", "$roots");
            };
            if framed {
                function.locals.push(("$frame".into(), Wasm::I32));
                self.emit("i32.const", 4 * *slots);
                self.emit("call", "$enter");
                self.emit("local.set", "$frame");
                for slot in 0..*slots {
                    self.emit("local.get", "$frame");
                    self.emit("i32.const", 0);
                    self.emit("i32.store", 4 * slot);
                }
            }
            let mut body = std::mem::take(&mut function.body).into_iter();
            while let Some(instruction) = body.next() {
                match (instruction.op, &instruction.arg) {
                    (ROOT, Arg::Whole(slot)) => {
                        let name = body.next().unwrap().arg;
                        if framed {
                            self.emit("local.get", "$frame");
                            self.emit("local.get", name);
                            self.emit("i32.store", 4 * slot);
                        }
                    }
                    (SAFE_POINT, _) => {
                        self.emit("global.get", "$budget");
                        self.emit("i32.const", 0);
                        self.emit("i32.lt_s", ());
                        let label = self.label("collect");
                        self.emit("if", Arg::Block(label, None));
                        self.emit("call", "$collect");
                        self.emit("end", ());
                    }
                    (op, _) => {
                        if op == "return" {
                            leave(self);
                        }
                        self.now.function.body.push(instruction);
                    }
                }
            }
            if self.now.function.body.last().map(|last| last.op) != Some("unreachable") {
                leave(self);
            }
            function.body = std::mem::take(&mut self.now.function.body);
        }
        has_frames
    }

    fn mark_globals(&mut self) -> Function {
        let program = self.checked.program;
        self.building(Function::new("$mark_globals", vec![], None), self.now.file, |to| {
            for &var in &program.globals {
                let symbol = to.symbol_of(var);
                if to.is_address(to.checked.symbols[symbol].ty) {
                    to.emit("global.get", to.symbols[&symbol].clone());
                    to.emit("call", "$mark");
                }
            }
        }).0
    }

    // Helpers

    fn emit(&mut self, op: &'static str, arg: impl Into<Arg>) {
        self.now.function.body.push(Instruction { op, arg: arg.into() });
    }

    /// i64.add and the like, with the type in front
    fn emit_for(&mut self, wasm: Wasm, op: &str, arg: impl Into<Arg>) {
        let names = match wasm {
            Wasm::I32 => ["i32.load", "i32.store", "i32.const", "i32.eq", "i32.ne", "", "", "", "", "", ""],
            Wasm::I64 => ["i64.load", "i64.store", "i64.const", "i64.eq", "i64.ne", "i64.lt_s", "i64.gt_s", "i64.le_s",
                "i64.ge_s", "i64.add", ""],
            Wasm::F64 => ["f64.load", "f64.store", "f64.const", "f64.eq", "f64.ne", "f64.lt", "f64.gt", "f64.le",
                "f64.ge", "f64.add", "f64.sub"],
        };
        let place = ["load", "store", "const", "eq", "ne", "lt", "gt", "le", "ge", "add", "sub"].iter().position(|own| *own == op);
        self.emit(names[place.unwrap()], arg);
    }

    /// Two files can both have a QUEST hit. The second is $quest_hit.2
    fn unique(&mut self, name: String) -> Name {
        let times = self.taken.entry(name.clone()).or_default();
        *times += 1;
        if *times == 1 { name.into() } else { format!("{name}.{times}").into() }
    }

    fn label(&mut self, name: &str) -> Name {
        self.label_count += 1;
        format!("${name}_{}", self.label_count).into()
    }

    fn open(&mut self, op: &'static str, label: &Name) {
        self.emit(op, Arg::Block(label.clone(), None));
    }

    /// An if that may leave something on the stack
    fn open_if(&mut self, name: &str, result: Option<Wasm>) {
        let label = self.label(name);
        self.emit("if", Arg::Block(label, result));
    }

    fn end(&mut self) {
        self.emit("end", ());
    }

    /// Send ``emit`` to another function for a while.
    fn building(&mut self, function: Function, file: File, body: impl FnOnce(&mut Self)) -> Built {
        let outer = std::mem::replace(&mut self.now, Building { function, file, ..Building::default() });
        body(self);
        let done = std::mem::replace(&mut self.now, outer);
        (done.function, done.slots.len())
    }

    fn local(&mut self, name: &str, wasm: Wasm) -> Name {
        let function = &mut self.now.function;
        let name: Name = format!("${name}_{}", function.params.len() + function.locals.len()).into();
        function.locals.push((name.clone(), wasm));
        name
    }

    fn take_temporary(&mut self, wasm: Wasm) -> (Name, Wasm) {
        match self.now.free.iter().position(|(_, own)| *own == wasm) {
            Some(i) => self.now.free.remove(i),
            None => (self.local("temp", wasm), wasm),
        }
    }

    fn temporary(&mut self, wasm: Wasm, body: impl FnOnce(&mut Self, &Name)) {
        let found = self.take_temporary(wasm);
        body(self, &found.0);
        self.now.free.push(found);
    }

    fn position(&mut self, id: Id) {
        if self.in_library() {
            self.emit("global.get", "$call_line");
            self.emit("global.get", "$call_col");
            return;
        }
        // The file goes in the upper bits, see mythos.mjs. The main one is 0
        let main = self.checked.files.len() - 1;
        let file = if self.now.file == main { 0 } else { self.now.file + 1 };
        let (line, col) = self.checked.tree.place(id);
        self.emit("i32.const", ((file as u32) << 20 | line) as i32);
        self.emit("i32.const", col as i32);
    }

    /// Address of a piece of text stored inside the module
    fn song(&mut self, text: &Name) -> u32 {
        if text.is_empty() {
            return 0;
        }
        if let Some(&known) = self.songs.get(text) {
            return known;
        }
        let address = self.data_end.next_multiple_of(4);
        let mut data = (text.len() as u32).to_le_bytes().to_vec();
        data.extend(text.as_bytes());
        self.data_end = address + data.len() as u32;
        self.module.data.push((address, data));
        self.songs.insert(text.clone(), address);
        address
    }

    // QUESTs and values that are built when declared

    fn quest(&mut self, quest: Id) -> Built {
        let info = self.info(quest).clone();
        let Kind::Quest { params, body, .. } = self.kind(quest) else { unreachable!() };
        let mut own = vec![];
        for (i, &param) in params.iter().enumerate() {
            let name: Name = format!("${}_{i}", self.name(param)).into();
            let symbol = self.symbol_of(param);
            self.symbols.insert(symbol, name.clone());
            own.push((name, self.wasm(self.checked.symbols[symbol].ty)));
        }
        let name = self.quests[&self.info_id(quest)].clone();
        let function = Function::new(name, own.clone(), self.checked.types.wasm(info.reward));
        let file = self.checked.tree[quest].file;
        self.building(function, file, |to| {
            for (&ty, (name, _)) in info.params.iter().zip(&own) {
                if to.is_address(ty) {
                    to.root(name);
                }
            }
            let start = to.now.function.body.len();
            if let Some(body) = &body {
                to.block(body);
            } else {
                for (name, _) in &own {
                    to.emit("local.get", name);
                }
                to.position(quest);
                let host = to.hosted(quest, &info, own);
                to.emit("call", host);
            }
            to.add_safe_point(start);
            if info.reward != NOTHING && body.is_some() {
                to.emit("unreachable", ()); // the checker made sure of this
            }
        })
    }

    /// What does the work for a QUEST without a block. When runtime.txt doesn't
    /// have it, the computer has to do it, by a name that also tells how to
    /// read its values: read(SONG) SONG
    fn hosted(&mut self, quest: Id, info: &QuestInfo, mut params: Vec<(Name, Wasm)>) -> Name {
        let file = self.checked.files[self.now.file].name.clone();
        let name = self.name(quest);
        let own: Name = format!("${file}.{name}").into();
        if self.runtime.contains(&own) {
            return own;
        }
        params.extend([("$line".into(), Wasm::I32), ("$col".into(), Wasm::I32)]);
        let types = &self.checked.types;
        let function = Function::new(format!("$host_{file}.{name}"), params, types.wasm(info.reward));
        let takes: Vec<String> = info.params.iter().map(|ty| types.name(*ty)).collect();
        let gives = if info.reward == NOTHING { String::new() } else { format!(" {}", types.name(info.reward)) };
        let host = function.name.clone();
        self.module.imports.push(Import { module: file, field: format!("{name}({}){gives}", takes.join(", ")), function });
        host
    }

    /// For a mistake while something in the library runs, like reading a file
    /// that isn't there. The line in your own file is what helps then.
    fn remember_call(&mut self, id: Id, target: Option<QuestId>) -> bool {
        let is_library = target.map_or(true, |quest| {
            let node = self.checked.quests[quest].node;
            self.checked.files[self.checked.tree[node].file].is_library
        });
        if !self.uses_library || self.in_library() || !is_library {
            return false;
        }
        self.position(id);
        self.emit("global.set", "$call_col");
        self.emit("global.set", "$call_line");
        true
    }

    /// The library is done, so later mistakes are on lines of their own.
    fn forget_call(&mut self) {
        for name in ["$call_line", "$call_col"] {
            self.emit("i32.const", 0);
            self.emit("global.set", name);
        }
    }

    /// Push the value that a declaration has when it isn't given one.
    fn default(&mut self, ty: Type) {
        if self.checked.types.chest(ty).is_some() {
            let maker = self.chest_maker(ty);
            self.emit("call", maker);
        } else {
            let wasm = self.wasm(ty);
            self.emit_for(wasm, "const", zero(wasm));
        }
    }

    /// The name for the maker of a type, and whether it still has to be made
    fn maker(&mut self, ty: Type, name: impl FnOnce(&Self) -> String) -> (Name, Option<usize>) {
        if let Some(&known) = self.maker_of.get(&ty) {
            return (self.makers[known].1.clone(), None);
        }
        let name = name(self);
        let name = self.unique(name);
        let place = self.makers.len();
        self.makers.push((ty, name.clone(), None));
        self.maker_of.insert(ty, place);
        (name, Some(place))
    }

    fn chest_maker(&mut self, ty: Type) -> Name {
        let node = self.checked.types.chest(ty).unwrap().node;
        let (name, new) = self.maker(ty, |own| format!("$chest_{}", own.name(node)));
        let Some(place) = new else { return name };
        let chest = self.checked.types.chest(ty).unwrap();
        let (byte_size, address_count) = (chest.byte_size, chest.address_count);
        let fields: Vec<(Id, Type, u32)> = chest.fields.iter().map(|field| (field.var, field.ty, field.offset)).collect();
        let function = Function::new(name.clone(), vec![], Some(Wasm::I32));
        let built = self.building(function, self.checked.tree[node].file, |to| {
            let chest = to.local("chest", Wasm::I32);
            to.emit("i32.const", byte_size);
            to.emit("call", "$new_block");
            to.emit("local.set", &chest);
            if address_count > 0 {
                to.emit("local.get", &chest);
                to.emit("i32.const", address_count);
                to.emit("i32.store", ());
                to.emit("local.get", &chest);
                to.emit("call", "$has_addresses");
            }
            to.root(&chest);
            for (var, ty, offset) in fields {
                to.emit("local.get", &chest);
                to.first_value(var, ty);
                to.emit_for(to.wasm(ty), "store", offset);
            }
            to.emit("local.get", &chest);
        });
        self.makers[place].2 = Some(built);
        name
    }

    /// A function that takes every size and returns a filled array
    fn array_maker(&mut self, ty: Type) -> Name {
        let types = self.checked.types;
        let (deep, base, item) = (types.depth(ty), types.innermost(ty), types.item(ty).unwrap());
        let (name, new) = self.maker(ty, |own| {
            let shown = types.name(base);
            let shown = match types.chest(base) {
                Some(chest) => own.name(chest.node).to_string(),
                None => shown.split(['<', '(']).next().unwrap().to_string(),
            };
            format!("$array_{shown}_{deep}")
        });
        let Some(place) = new else { return name };
        let sizes: Vec<(Name, Wasm)> = (0..deep).map(|i| (format!("$size_{i}").into(), Wasm::I64)).collect();
        let mut params = sizes;
        params.extend([("$line".into(), Wasm::I32), ("$col".into(), Wasm::I32)]);
        let function = Function::new(name.clone(), params.clone(), Some(Wasm::I32));
        let built = self.building(function, self.now.file, |to| {
            let array = to.local("array", Wasm::I32);
            to.emit("local.get", "$size_0");
            to.emit("i32.const", types.size(item));
            to.emit("local.get", "$line");
            to.emit("local.get", "$col");
            to.emit("call", "$new_array");
            to.emit("local.set", &array);
            if types.is_address(item) {
                to.emit("local.get", &array);
                to.emit("call", "$has_addresses");
            }
            to.root(&array);
            if deep > 1 || types.chest(base).is_some() {
                to.each_item(&array, item, |to| {
                    if deep > 1 {
                        for (name, _) in &params[1..] {
                            to.emit("local.get", name);
                        }
                        let maker = to.array_maker(item);
                        to.emit("call", maker);
                    } else {
                        to.default(base);
                    }
                    to.emit_for(to.wasm(item), "store", 8);
                });
            }
            to.emit("local.get", &array);
        });
        self.makers[place].2 = Some(built);
        name
    }

    /// Loop over an array. The body starts with the item's address pushed, 8
    /// bytes too low, so it has to use offset 8.
    fn each_item(&mut self, array: &Name, item: Type, body: impl FnOnce(&mut Self)) {
        let (done, again) = (self.label("done"), self.label("again"));
        self.temporary(Wasm::I32, |to, i| {
            to.emit("i32.const", 0);
            to.emit("local.set", i);
            to.open("block", &done);
            to.open("loop", &again);
            to.emit("local.get", i);
            to.emit("local.get", array);
            to.emit("i32.load", ());
            to.emit("i32.ge_u", ());
            to.emit("br_if", &done);
            to.emit("local.get", array);
            to.emit("local.get", i);
            to.emit("i32.const", to.checked.types.size(item));
            to.emit("i32.mul", ());
            to.emit("i32.add", ());
            body(to);
            to.emit("local.get", i);
            to.emit("i32.const", 1);
            to.emit("i32.add", ());
            to.emit("local.set", i);
            to.emit("br", &again);
            to.end();
            to.end();
        });
    }

    fn first_value(&mut self, var: Id, ty: Type) {
        let Kind::Var { init, dims, .. } = self.kind(var) else { unreachable!() };
        let is_literal = init.is_some_and(|init| matches!(self.checked.tree[init].kind, Kind::ArrayLit { .. }));
        if let Some(init) = init.filter(|_| !is_literal) {
            self.expr(init);
            return;
        }
        if dims.is_empty() {
            self.default(ty);
            return;
        }
        for size in dims.iter().flatten() {
            self.expr(*size);
        }
        for _ in dims.len()..self.checked.types.depth(ty) {
            self.emit("i64.const", 0); // T list[] = {a, b}; where T is an array itself
        }
        self.position(var);
        let maker = self.array_maker(ty);
        self.emit("call", maker);
        if let Some(init) = init {
            self.fill(init, ty);
        }
    }

    /// Store a literal's values in the array on the stack, and leave it there.
    fn fill(&mut self, literal: Id, ty: Type) {
        let Kind::ArrayLit { items } = self.kind(literal) else { unreachable!() };
        let item_type = self.checked.types.item(ty).unwrap();
        self.temporary(Wasm::I32, |to, array| {
            to.emit("local.set", array);
            if to.calls_quest(literal) {
                to.root(array);
            }
            for (i, &item) in items.iter().enumerate() {
                to.emit("local.get", array);
                to.emit("i64.const", i);
                to.emit("i32.const", to.checked.types.size(item_type));
                to.position(item);
                to.emit("call", "$item_at");
                if matches!(to.checked.tree[item].kind, Kind::ArrayLit { .. }) {
                    // This one already exists, so fill it instead of replacing it
                    to.emit("i32.load", ());
                    to.fill(item, item_type);
                    to.emit("drop", ());
                } else {
                    to.expr(item);
                    to.emit_for(to.wasm(item_type), "store", ());
                }
            }
            to.emit("local.get", array);
        });
    }

    fn initialise(&mut self, var: Id) {
        let symbol = self.symbol_of(var);
        let Symbol { ty, is_global, .. } = self.checked.symbols[symbol];
        self.first_value(var, ty);
        if !is_global {
            let name = self.local(&self.name(var), self.wasm(ty));
            self.symbols.insert(symbol, name);
        }
        self.set(symbol);
    }

    fn set(&mut self, symbol: Sym) {
        let name = self.symbols[&symbol].clone();
        let Symbol { ty, is_global, .. } = self.checked.symbols[symbol];
        self.emit(if is_global { "global.set" } else { "local.set" }, &name);
        if self.is_address(ty) && !is_global {
            self.root(&name);
        }
    }

    // Statements

    fn block(&mut self, statements: &[Id]) {
        for &id in statements {
            let count = self.now.held.len();
            self.statement(id);
            let done: Vec<_> = self.now.held.drain(count..).collect();
            self.now.free.extend(done);
        }
    }

    fn statement(&mut self, id: Id) {
        match self.kind(id) {
            Kind::Declare { vars } => vars.into_iter().for_each(|var| self.initialise(var)),
            Kind::ExprStatement { value } => {
                self.expr(value);
                if self.ty(value) != NOTHING {
                    self.emit("drop", ());
                }
            }
            Kind::Assign { target, op, value } => self.assign(id, target, op, value),
            Kind::Offer { target } => {
                let ty = self.ty(target);
                self.store(target, &[], |to| {
                    to.emit("call", "$offer");
                    if ty != SONG {
                        to.convert(id, SONG, ty);
                    }
                });
            }
            Kind::Echo { value } => {
                match value { Some(value) => self.expr(value), None => self.emit("i32.const", 0) }
                self.emit("call", "$echo");
            }
            Kind::Trial { branches, verdict } => {
                for (test, body) in &branches {
                    let label = self.label("trial");
                    self.expr(*test);
                    self.open("if", &label);
                    self.block(body);
                    self.emit("else", ());
                }
                self.block(verdict.as_deref().unwrap_or_default());
                branches.iter().for_each(|_| self.end());
            }
            Kind::Hydra { subject, heads, slain } => self.hydra(subject, &heads, slain.as_deref().unwrap_or_default()),
            Kind::Prophecy { condition, body } => self.repeat(|to, stop, skip| {
                to.expr(condition);
                to.emit("i32.eqz", ());
                to.emit("br_if", stop);
                to.loop_body(stop, skip, &body);
            }),
            Kind::Chrono { target, past, future, day, body } => self.chrono(id, target, past, future, day, &body),
            Kind::Hermes { target, source, body } => self.hermes(id, target, source, &body),
            Kind::Jump(jump) => {
                let (_, label) = self.now.exits.iter().rev().find(|(own, _)| *own == jump).unwrap().clone();
                self.emit("br", label);
            }
            Kind::Bestow { value } => {
                if let Some(value) = value {
                    self.expr(value);
                }
                self.emit("return", ());
            }
            _ => unreachable!(),
        }
    }

    /// Store what the body pushes into a variable, field or array item.
    /// ``later`` is what runs before it is stored.
    fn store(&mut self, target: Id, later: &[Id], body: impl FnOnce(&mut Self)) {
        if matches!(self.checked.tree[target].kind, Kind::Name { .. }) {
            body(self);
            self.set(self.symbol_of(target));
        } else {
            let offset = self.address(target, later);
            body(self);
            self.emit_for(self.wasm(self.ty(target)), "store", offset);
        }
    }

    fn assign(&mut self, id: Id, target: Id, op: Option<Op>, value: Id) {
        let ty = self.ty(target);
        let Some(op) = op else {
            self.store(target, &[value], |to| to.expr(value));
            return;
        };
        if matches!(self.checked.tree[target].kind, Kind::Name { .. }) {
            self.operand(target, &[value]);
            self.expr(value);
            self.operate(id, op, ty);
            self.set(self.symbol_of(target));
            return;
        }
        // Work the address out only once: a[next()] += 1; calls next() once.
        let offset = self.address(target, &[value]);
        let wasm = self.wasm(ty);
        self.temporary(Wasm::I32, |to, address| {
            to.emit("local.tee", address);
            to.emit("local.get", address);
            to.emit_for(wasm, "load", offset);
            if to.is_address(ty) {
                to.keep(&[value]);
            }
            to.expr(value);
            to.operate(id, op, ty);
            to.emit_for(wasm, "store", offset);
        });
    }

    fn hydra(&mut self, subject: Id, heads: &[Id], slain: &[Id]) {
        let (end, to_slain) = (self.label("hydra_end"), self.label("slain"));
        let labels: Vec<Name> = heads.iter().map(|_| self.label("head")).collect();
        let ty = self.ty(subject);
        let kept = self.local("subject", self.wasm(ty));
        self.expr(subject);
        self.emit("local.set", &kept);
        if self.is_address(ty) {
            self.root(&kept);
        }
        // One nested block per HEAD. Leaving a block lands right after it,
        // which is where the code of that HEAD is.
        for label in [&end, &to_slain].into_iter().chain(labels.iter().rev()) {
            self.open("block", label);
        }
        let heads: Vec<(Id, Block)> = heads.iter().map(|head| match self.kind(*head) {
            Kind::Head { value, body } => (value, body),
            _ => unreachable!(),
        }).collect();
        for ((value, _), label) in heads.iter().zip(&labels) {
            self.emit("local.get", &kept);
            self.expr(*value);
            self.compare(Op::Eq, ty);
            self.emit("br_if", label);
        }
        self.emit("br", &to_slain);
        self.now.exits.push((Jump::Chop, end));
        for (_, body) in &heads {
            self.end();
            self.block(body);
        }
        self.end();
        self.block(slain);
        self.now.exits.pop();
        self.end();
    }

    /// A loop with STOP and SKIP. The body pushes code that runs each time.
    fn repeat(&mut self, body: impl FnOnce(&mut Self, &Name, &Name)) {
        let (stop, again, skip) = (self.label("stop"), self.label("again"), self.label("skip"));
        self.open("block", &stop);
        self.open("loop", &again);
        let start = self.now.function.body.len();
        body(self, &stop, &skip);
        self.emit("br", &again);
        self.add_safe_point(start);
        self.end();
        self.end();
    }

    fn loop_body(&mut self, stop: &Name, skip: &Name, body: &[Id]) {
        self.open("block", skip);
        self.now.exits.extend([(Jump::Stop, stop.clone()), (Jump::Skip, skip.clone())]);
        self.block(body);
        self.now.exits.truncate(self.now.exits.len() - 2);
        self.end();
    }

    /// The name that a loop gives its values to, as an expression
    fn loop_name(&mut self, target: Id) -> Id {
        let Kind::Var { name, symbol: Some(symbol), .. } = self.kind(target) else { return target };
        let ty = self.checked.symbols[symbol].ty;
        let local = self.local(&name, self.wasm(ty));
        self.symbols.insert(symbol, local);
        let place = self.checked.tree.place(target);
        let new = self.checked.tree.add(place, self.now.file, Kind::Name { name, symbol: Some(symbol), quest: None });
        self.checked.tree[new].ty = ty;
        new
    }

    fn chrono(&mut self, id: Id, target: Id, past: Id, future: Id, day: Option<Id>, body: &[Id]) {
        let target = self.loop_name(target);
        let wasm = self.wasm(self.ty(target));
        let (end, step) = (self.local("future", wasm), self.local("day", wasm));
        self.store(target, &[past], |to| to.expr(past));
        self.expr(future);
        self.emit("local.set", &end);
        match day {
            Some(day) => self.expr(day),
            None if wasm == Wasm::F64 => self.emit("f64.const", 1.0),
            None => self.emit("i64.const", 1),
        }
        self.emit("local.set", &step);
        if wasm == Wasm::F64 {
            // 0.1 + 0.1 + 0.1 is a tiny bit more than 0.3. That still counts as
            // FUTURE, so let it go on for a millionth of a step.
            self.emit("local.get", &end);
            self.emit("local.get", &step);
            self.emit("f64.const", 1e-6);
            self.emit("f64.mul", ());
            self.emit("f64.add", ());
            self.emit("local.set", &end);
        }
        if day.is_some_and(|day| self.checked.tree.constant_number(day).unwrap_or(0.0) == 0.0) {
            self.emit("local.get", &step);
            self.emit_for(wasm, "const", zero(wasm));
            self.never_moves(day.unwrap(), wasm);
        }
        self.repeat(|to, stop, skip| {
            // Counting up it stops above FUTURE, counting down below it.
            for op in ["gt", "lt"] {
                to.expr(target);
                to.emit("local.get", &end);
                to.emit_for(wasm, op, ());
            }
            to.emit("local.get", &step);
            to.emit_for(wasm, "const", zero(wasm));
            to.emit_for(wasm, "gt", ());
            to.emit("select", ());
            to.emit("br_if", stop);
            to.loop_body(stop, skip, body);
            to.temporary(wasm, |to, following| {
                to.expr(target);
                to.emit("local.get", &step);
                to.emit_for(wasm, "add", ());
                to.emit("local.tee", following);
                to.expr(target);
                to.never_moves(day.unwrap_or(id), wasm);
                if wasm == Wasm::I64 {
                    // Past the last GOLD there is, so past FUTURE too
                    to.emit("local.get", following);
                    to.expr(target);
                    to.emit("i64.xor", ());
                    to.emit("local.get", following);
                    to.emit("local.get", &step);
                    to.emit("i64.xor", ());
                    to.emit("i64.and", ());
                    to.emit("i64.const", 0);
                    to.emit("i64.lt_s", ());
                    to.emit("br_if", stop);
                }
                to.store(target, &[], |to| to.emit("local.get", following));
            });
        });
    }

    /// Stop the program when the two values on the stack are the same.
    fn never_moves(&mut self, id: Id, wasm: Wasm) {
        self.emit_for(wasm, "eq", ());
        self.fail_if("never_moves", runtime::DAY_TOO_SMALL, id);
    }

    fn fail_if(&mut self, name: &str, failure: u32, id: Id) {
        self.open_if(name, None);
        self.emit("i32.const", failure);
        self.position(id);
        self.emit("i32.const", 0);
        self.emit("call", "$fail");
        self.emit("unreachable", ());
        self.end();
    }

    fn hermes(&mut self, id: Id, target: Id, source: Id, body: &[Id]) {
        let from = self.local("source", Wasm::I32);
        self.expr(source);
        self.emit("local.set", &from);
        self.root(&from);
        let target = self.loop_name(target);
        let position = self.local("position", Wasm::I32);
        self.emit("i32.const", 0);
        self.emit("local.set", &position);
        let item = self.checked.types.item(self.ty(source));
        self.repeat(|to, stop, skip| {
            to.emit("local.get", &position);
            to.emit("local.get", &from);
            to.emit("i32.load", ());
            to.emit("i32.ge_u", ());
            to.emit("br_if", stop);
            if let Some(item) = item {
                to.store(target, &[], |to| {
                    to.emit("local.get", &from);
                    to.emit("local.get", &position);
                    to.emit("i32.const", to.checked.types.size(item));
                    to.emit("i32.mul", ());
                    to.emit("i32.add", ());
                    to.emit_for(to.wasm(item), "load", 8);
                    if item == GOLD && to.ty(target) == SILVER {
                        to.convert(id, GOLD, SILVER);
                    }
                });
                to.emit("i32.const", 1);
            } else {
                to.temporary(Wasm::I32, |to, character| {
                    to.emit("local.get", &from);
                    to.emit("local.get", &position);
                    to.emit("call", "$song_character");
                    to.emit("local.set", character);
                    if to.calls_quest(target) {
                        to.root(character);
                    }
                    to.store(target, &[], |to| to.emit("local.get", character));
                    to.emit("local.get", character);
                    to.emit("i32.load", ());
                });
            }
            // The step is on the stack: one item, or the bytes of a character.
            // Move on before the body runs, so SKIP doesn't need to.
            to.emit("local.get", &position);
            to.emit("i32.add", ());
            to.emit("local.set", &position);
            to.loop_body(stop, skip, body);
        });
    }

    // Expressions

    /// Push a value that is needed after ``later`` has run.
    fn operand(&mut self, id: Id, later: &[Id]) {
        self.expr(id);
        if self.is_address(self.ty(id)) {
            self.keep(later);
        }
    }

    /// Push the value of an expression.
    fn expr(&mut self, id: Id) {
        let ty = self.ty(id);
        match self.kind(id) {
            Kind::Num(text) if ty == GOLD => self.emit("i64.const", text.parse::<i64>().unwrap()),
            Kind::Num(text) => self.emit("f64.const", text.parse::<f64>().unwrap()),
            Kind::Text(text) => {
                let address = self.song(&text);
                self.emit("i32.const", address);
            }
            Kind::Bool(value) => self.emit("i32.const", i32::from(value)),
            Kind::Nothing => self.emit("i32.const", 0),
            Kind::Name { quest: Some(quest), .. } => {
                // The QUEST itself is its place in the table of the module
                let name = self.quests[&quest].clone();
                let place = *self.in_table.entry(name.clone()).or_insert_with(|| {
                    self.module.table.push(name);
                    self.module.table.len()
                });
                self.emit("i32.const", place);
            }
            Kind::Name { symbol: Some(symbol), .. } => {
                let is_global = self.checked.symbols[symbol].is_global;
                let name = self.symbols[&symbol].clone();
                self.emit(if is_global { "global.get" } else { "local.get" }, name);
                if is_global && self.checked.types.is_quest(ty) {
                    // Something above its declaration can already run a QUEST that uses it
                    self.temporary(Wasm::I32, |to, quest| {
                        to.emit("local.tee", quest);
                        to.emit("i32.eqz", ());
                        to.fail_if("no_quest", runtime::NO_QUEST, id);
                        to.emit("local.get", quest);
                    });
                }
            }
            Kind::Index { base, index } if self.ty(base) == SONG => {
                self.operand(base, &[index]);
                self.expr(index);
                self.position(index);
                self.emit("call", "$song_at");
            }
            Kind::Index { .. } | Kind::Field { .. } => {
                let offset = self.address(id, &[]);
                self.emit_for(self.wasm(ty), "load", offset);
            }
            Kind::Call { name, args, target, callee } => self.call(id, &name, &args, target, callee),
            Kind::Convert { value } => {
                self.expr(value);
                self.convert(id, self.ty(value), ty);
            }
            Kind::Unary { op: Op::Not, operand } => {
                self.expr(operand);
                self.emit("i32.eqz", ());
            }
            Kind::Unary { operand, .. } if ty == SILVER => {
                self.expr(operand);
                self.emit("f64.neg", ());
            }
            Kind::Unary { operand, .. } => match &self.checked.tree[operand].kind {
                Kind::Num(text) if text.parse::<i64>().unwrap() > 0 => self.emit("i64.const", -text.parse::<i64>().unwrap()),
                _ => {
                    self.emit("i64.const", 0);
                    self.expr(operand);
                    self.operate(id, Op::Sub, GOLD);
                }
            },
            Kind::Binary { op, left, right } => self.binary(id, op, left, right),
            _ => unreachable!(),
        }
    }

    fn binary(&mut self, id: Id, op: Op, left: Id, right: Id) {
        self.operand(left, &[right]);
        match op {
            // The right side only runs when the left side didn't decide it.
            Op::And => {
                self.open_if("and", Some(Wasm::I32));
                self.expr(right);
                self.emit("else", ());
                self.emit("i32.const", 0);
                self.end();
            }
            Op::Or => {
                self.open_if("or", Some(Wasm::I32));
                self.emit("i32.const", 1);
                self.emit("else", ());
                self.expr(right);
                self.end();
            }
            _ => {
                self.expr(right);
                if op.is_math() {
                    self.operate(id, op, self.ty(id));
                } else {
                    let ty = if self.ty(left) == NONE { self.ty(right) } else { self.ty(left) };
                    self.compare(op, ty);
                }
            }
        }
    }

    /// Push where a field or array item is, and return the offset to add.
    fn address(&mut self, id: Id, later: &[Id]) -> u32 {
        match self.kind(id) {
            Kind::Field { base, name } => {
                self.operand(base, later);
                self.position(id);
                self.emit("call", "$open_chest");
                self.checked.types.field(self.ty(base), &name).unwrap().offset
            }
            Kind::Index { base, index } => {
                let later: Vec<Id> = [index].into_iter().chain(later.iter().copied()).collect();
                self.operand(base, &later);
                self.expr(index);
                self.emit("i32.const", self.checked.types.size(self.ty(id)));
                self.position(index);
                self.emit("call", "$item_at");
                0
            }
            _ => unreachable!(),
        }
    }

    fn call(&mut self, id: Id, name: &str, args: &[Id], target: Option<QuestId>, callee: Option<Id>) {
        if let Some(callee) = callee {
            self.call_holder(id, args, callee);
            return;
        }
        for (i, &arg) in args.iter().enumerate() {
            self.operand(arg, &args[i + 1..]);
        }
        if let Some(target) = target {
            let is_remembered = self.remember_call(id, Some(target));
            self.emit("call", self.quests[&target].clone());
            if is_remembered {
                self.forget_call();
            }
            return;
        }
        let found = self.ty(args[0]);
        match name {
            "GEMINI" => self.emit("call", "$twin"),
            "ORACLE" => {
                // The value itself doesn't matter, but working it out can do something
                self.emit("drop", ());
                let address = self.song(&self.checked.types.name(found).into());
                self.emit("i32.const", address);
            }
            "MEASURE" if found == SONG => self.emit("call", "$song_length"),
            "MEASURE" => {
                self.emit("i32.load", ());
                self.emit("i64.extend_i32_u", ());
            }
            "LEAST" if found == SILVER => self.emit("f64.min", ()),
            "GREATEST" if found == SILVER => self.emit("f64.max", ()),
            "LEAST" | "GREATEST" => self.temporary(Wasm::I64, |to, a| to.temporary(Wasm::I64, |to, b| {
                to.emit("local.set", b);
                to.emit("local.tee", a);
                for operand in [b, a, b] {
                    to.emit("local.get", operand);
                }
                to.emit(if name == "LEAST" { "i64.lt_s" } else { "i64.gt_s" }, ());
                to.emit("select", ());
            })),
            "ABSOLUTE" if found == SILVER => self.emit("f64.abs", ()),
            "ABSOLUTE" => self.temporary(Wasm::I64, |to, number| {
                to.emit("local.tee", number);
                to.emit("i64.const", 0);
                to.emit("i64.lt_s", ());
                to.open_if("negative", Some(Wasm::I64));
                to.emit("i64.const", 0);
                to.emit("local.get", number);
                to.operate(id, Op::Sub, GOLD);
                to.emit("else", ());
                to.emit("local.get", number);
                to.end();
            }),
            _ => self.convert(id, found, self.ty(id)),
        }
    }

    /// Call a QUEST that a variable or field holds.
    fn call_holder(&mut self, id: Id, args: &[Id], callee: Id) {
        let types = self.checked.types;
        let Shape::Quest(params, reward) = types.shape(self.ty(callee)) else { unreachable!() };
        let signature = Rc::new((params.iter().map(|ty| self.wasm(*ty)).collect::<Vec<_>>(), types.wasm(*reward)));
        self.temporary(Wasm::I32, |to, quest| {
            to.expr(callee);
            to.emit("local.set", quest);
            for (i, &arg) in args.iter().enumerate() {
                to.operand(arg, &args[i + 1..]);
            }
            if !to.in_library() {
                let is_remembered = to.remember_call(id, None);
                to.emit("local.get", quest);
                to.emit("call_indirect", Arg::Signature(signature));
                if is_remembered {
                    to.forget_call();
                }
                return;
            }
            // The library calls a QUEST that it was given. That one can use the
            // library too, so the line has to be put back afterwards
            to.temporary(Wasm::I32, |to, line| to.temporary(Wasm::I32, |to, col| {
                for (from, kept) in [("$call_line", line), ("$call_col", col)] {
                    to.emit("global.get", from);
                    to.emit("local.set", kept);
                }
                to.emit("local.get", quest);
                to.emit("call_indirect", Arg::Signature(signature));
                for (from, kept) in [("$call_line", line), ("$call_col", col)] {
                    to.emit("local.get", kept);
                    to.emit("global.set", from);
                }
            }));
        });
    }

    /// Turn the value on the stack into another type.
    fn convert(&mut self, id: Id, found: Type, wanted: Type) {
        let function = match (found, wanted) {
            _ if found == wanted => return,
            (GOLD, SILVER) => return self.emit("f64.convert_i64_s", ()),
            (FATE, _) => {
                self.open_if("fate", Some(Wasm::I32));
                let blessed = self.song(&"BLESSED".into());
                self.emit("i32.const", blessed);
                self.emit("else", ());
                let cursed = self.song(&"CURSED".into());
                self.emit("i32.const", cursed);
                return self.end();
            }
            (GOLD, _) => return self.emit("call", "$gold_to_song"),
            (SILVER, SONG) => return self.emit("call", "$silver_to_song"),
            (SILVER, _) => "$silver_to_gold",
            (_, GOLD) => "$song_to_gold",
            (_, SILVER) => "$song_to_silver",
            _ => {
                for word in ["BLESSED", "CURSED"] {
                    let address = self.song(&word.into());
                    self.emit("i32.const", address);
                }
                "$song_to_fate"
            }
        };
        self.position(id);
        self.emit("call", function);
    }

    /// Apply + - * / % ^ to the two values on the stack.
    fn operate(&mut self, id: Id, op: Op, ty: Type) {
        if ty == SONG {
            self.emit("call", "$song_join");
            return;
        }
        if ty == SILVER {
            match op {
                Op::Add => self.emit("f64.add", ()),
                Op::Sub => self.emit("f64.sub", ()),
                Op::Mul => self.emit("f64.mul", ()),
                Op::Pow => self.emit("call", "$pow"),
                _ => {
                    self.position(id);
                    self.emit("call", if op == Op::Div { "$silver_div" } else { "$silver_mod" });
                }
            }
            self.position(id);
            self.emit("call", "$silver_check");
            return;
        }
        self.position(id);
        self.emit("call", match op {
            Op::Add => "$gold_add",
            Op::Sub => "$gold_sub",
            Op::Mul => "$gold_mul",
            Op::Div => "$gold_div",
            Op::Mod => "$gold_mod",
            _ => "$gold_pow",
        });
    }

    fn compare(&mut self, op: Op, ty: Type) {
        let name = match op {
            Op::Eq => "eq", Op::Ne => "ne", Op::Lt => "lt", Op::Gt => "gt", Op::Lte => "le", _ => "ge",
        };
        if ty != SONG {
            self.emit_for(self.wasm(ty), name, ());
            return;
        }
        self.emit("call", "$song_compare");
        self.emit("i32.const", 0);
        self.emit(match op {
            Op::Eq => "i32.eq", Op::Ne => "i32.ne", Op::Lt => "i32.lt_s", Op::Gt => "i32.gt_s", Op::Lte => "i32.le_s", _ => "i32.ge_s",
        }, ());
    }
}

fn zero(wasm: Wasm) -> Arg {
    if wasm == Wasm::F64 { 0.0.into() } else { 0.into() }
}

/// A name for the text format, where [ ] ( ) and spaces can't be
fn plain(name: &str) -> String {
    let mut out = String::new();
    let mut before = true;
    for c in name.chars() {
        let fits = c.is_alphanumeric() || matches!(c, '_' | '<' | '>' | '.');
        if fits {
            out.push(c);
        } else if before {
            out.push('_');
        }
        before = fits;
    }
    out
}
