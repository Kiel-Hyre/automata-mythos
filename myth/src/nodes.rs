//! The syntax tree. The parser builds it, the checker fills in the fields
//! marked "checker", and the code generator reads both.
//!
//! All nodes are in one long list, and a node says which others belong to it
//! by their number in that list.

use std::cell::RefCell;
use std::collections::HashMap;
use std::ops::{Index, IndexMut};
use std::rc::Rc;

use crate::types::{Type, UNKNOWN};

pub type Name = Rc<str>;

/// The number of a node
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, PartialOrd, Ord)]
pub struct Id(pub u32);

/// The number of a file of the program, see Checker::files
pub type File = usize;
/// The number of a Symbol, see checker.rs
pub type Sym = usize;
/// The number of a QuestInfo, see checker.rs
pub type QuestId = usize;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Op {
    Add, Sub, Mul, Div, Mod, Pow,
    Eq, Ne, Gt, Gte, Lt, Lte,
    And, Or, Not,
}

impl Op {
    pub fn sign(self) -> &'static str {
        match self {
            Op::Add => "+", Op::Sub => "-", Op::Mul => "*", Op::Div => "/", Op::Mod => "%", Op::Pow => "^",
            Op::Eq => "==", Op::Ne => "!=", Op::Gt => ">", Op::Gte => ">=", Op::Lt => "<", Op::Lte => "<=",
            Op::And => "AND", Op::Or => "OR", Op::Not => "NOT",
        }
    }

    /// Does it work out a number, or also a SONG for +?
    pub fn is_math(self) -> bool {
        matches!(self, Op::Add | Op::Sub | Op::Mul | Op::Div | Op::Mod | Op::Pow)
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Jump { Stop, Skip, Chop }

impl Jump {
    pub fn word(self) -> &'static str {
        match self { Jump::Stop => "STOP", Jump::Skip => "SKIP", Jump::Chop => "CHOP" }
    }
}

pub type Block = Vec<Id>;

#[derive(Clone, Debug)]
pub enum Kind {
    // Expressions
    Num(Name),
    Text(Name),
    Bool(bool),
    /// NONE
    Nothing,
    /// ``symbol`` (checker) is what it stands for, or ``quest`` when that is a QUEST
    Name { name: Name, symbol: Option<Sym>, quest: Option<QuestId> },
    /// ``target`` (checker) is the QUEST with this name, and ``callee`` what
    /// holds the QUEST when that isn't its own name: math.add(2, 3)
    Call { name: Name, args: Vec<Id>, target: Option<QuestId>, callee: Option<Id> },
    Index { base: Id, index: Id },
    Field { base: Id, name: Name },
    Unary { op: Op, operand: Id },
    Binary { op: Op, left: Id, right: Id },
    /// Added by the checker where a value changes type by itself
    Convert { value: Id },
    /// Only where an array gets its name
    ArrayLit { items: Vec<Id> },

    // Declarations
    TypeName { name: Name },
    /// The type of something that holds a QUEST: QUEST<GOLD>. A parameter also
    /// says what that QUEST takes: QUEST<GOLD> how(GOLD n)
    QuestShape { params: Option<Vec<Id>>, reward: Option<Id>, reward_dims: usize },
    /// One name in a declaration such as GOLD a = 1, b[3]; A size that is left
    /// out is taken from the values
    Var { name: Name, dims: Vec<Option<Id>>, init: Option<Id>, type_name: Option<Id>, constant: bool, symbol: Option<Sym> },
    Param { type_name: Id, name: Name, dims: usize, symbol: Option<Sym> },
    Chest { name: Name, fields: Vec<Id>, info: Type },
    /// Without a body the computer does it, see library.rs. ``generics`` are
    /// the T of show<T>
    Quest { name: Name, params: Vec<Id>, reward: Option<Id>, reward_dims: usize, body: Option<Block>,
        generics: Vec<Id>, info: Option<QuestId> },

    // Statements
    Declare { vars: Vec<Id> },
    /// ``op`` is + for +=
    Assign { target: Id, op: Option<Op>, value: Id },
    ExprStatement { value: Id },
    Offer { target: Id },
    Echo { value: Option<Id> },
    /// The condition and block of TRIAL and each RETRIAL
    Trial { branches: Vec<(Id, Block)>, verdict: Option<Block> },
    Head { value: Id, body: Block },
    Hydra { subject: Id, heads: Vec<Id>, slain: Option<Block> },
    /// The target of a loop is a Var for a new name, or else an expression
    Chrono { target: Id, past: Id, future: Id, day: Option<Id>, body: Block },
    Hermes { target: Id, source: Id, body: Block },
    Prophecy { condition: Id, body: Block },
    Jump(Jump),
    Bestow { value: Option<Id> },
}

#[derive(Clone, Debug)]
pub struct Node {
    pub line: u32,
    pub col: u32,
    pub kind: Kind,
    /// The type of the value, for an expression (checker)
    pub ty: Type,
    /// Only right for what stands outside every block
    pub file: File,
    /// How many nodes there are inside each other here
    pub depth: u32,
}

/// SUMMON "arena" AS a;
#[derive(Clone, Debug)]
pub struct Summon {
    pub line: u32,
    pub col: u32,
    pub name: Name,
    /// What comes before the dot: a.hit, std.files.read
    pub alias: Option<Name>,
}

/// One file, or the whole program once all files are joined.
#[derive(Clone, Default)]
pub struct Program {
    pub summons: Vec<Summon>,
    pub chests: Vec<Id>,
    pub quests: Vec<Id>,
    pub globals: Vec<Id>,
    /// None in a file without OLYMPUS
    pub body: Option<Block>,
}

#[derive(Default)]
pub struct Tree {
    pub nodes: Vec<Node>,
    /// What never_ends found out before, see checker.rs
    pub endless: RefCell<HashMap<Id, bool>>,
}

impl Index<Id> for Tree {
    type Output = Node;
    fn index(&self, id: Id) -> &Node { &self.nodes[id.0 as usize] }
}

impl IndexMut<Id> for Tree {
    fn index_mut(&mut self, id: Id) -> &mut Node { &mut self.nodes[id.0 as usize] }
}

impl Tree {
    pub fn add(&mut self, (line, col): (u32, u32), file: File, kind: Kind) -> Id {
        let mut inside = vec![];
        parts_of(&kind, &mut inside);
        let depth = 1 + inside.iter().map(|&id| self[id].depth).max().unwrap_or(0);
        self.nodes.push(Node { line, col, kind, ty: UNKNOWN, file, depth });
        Id(self.nodes.len() as u32 - 1)
    }

    pub fn place(&self, id: Id) -> (u32, u32) {
        (self[id].line, self[id].col)
    }

    pub fn ty(&self, id: Id) -> Type {
        self[id].ty
    }

    /// The name of a variable, field, QUEST or anything else that has one.
    pub fn name(&self, id: Id) -> Option<&Name> {
        match &self[id].kind {
            Kind::Name { name, .. } | Kind::Call { name, .. } | Kind::Field { name, .. } | Kind::TypeName { name }
            | Kind::Var { name, .. } | Kind::Param { name, .. } | Kind::Chest { name, .. } | Kind::Quest { name, .. } => Some(name),
            _ => None,
        }
    }

    /// The nodes directly inside this one, in the order they are written.
    pub fn parts(&self, id: Id) -> Vec<Id> {
        let mut found = vec![];
        parts_of(&self[id].kind, &mut found);
        found
    }

    /// Every node in these trees, from top to bottom.
    pub fn walk(&self, start: impl IntoIterator<Item = Id>) -> Walk<'_> {
        let mut waiting: Vec<Id> = start.into_iter().collect();
        waiting.reverse();
        Walk { tree: self, waiting }
    }

    /// The same tree again, without anything that the checker filled in.
    pub fn copy(&mut self, id: Id) -> Id {
        let Node { line, col, mut kind, file, .. } = self[id].clone();
        change_parts(&mut kind, &mut |part| self.copy(part));
        match &mut kind {
            Kind::Name { symbol, quest, .. } => (*symbol, *quest) = (None, None),
            Kind::Call { target, .. } => *target = None,
            Kind::Var { symbol, .. } | Kind::Param { symbol, .. } => *symbol = None,
            Kind::Quest { info, .. } => *info = None,
            _ => {}
        }
        self.add((line, col), file, kind)
    }

    /// The lists of statements directly inside this node.
    pub fn blocks(&self, id: Id) -> Vec<&Block> {
        match &self[id].kind {
            Kind::Trial { branches, verdict } => branches.iter().map(|(_, body)| body).chain(verdict).collect(),
            Kind::Hydra { slain, .. } => slain.iter().collect(),
            Kind::Quest { body, .. } => body.iter().collect(),
            Kind::Head { body, .. } | Kind::Chrono { body, .. } | Kind::Hermes { body, .. }
            | Kind::Prophecy { body, .. } => vec![body],
            _ => vec![],
        }
    }
}

pub struct Walk<'a> {
    tree: &'a Tree,
    waiting: Vec<Id>,
}

impl Iterator for Walk<'_> {
    type Item = Id;

    fn next(&mut self) -> Option<Id> {
        let id = self.waiting.pop()?;
        let start = self.waiting.len();
        parts_of(&self.tree[id].kind, &mut self.waiting);
        self.waiting[start..].reverse();
        Some(id)
    }
}

fn parts_of(kind: &Kind, out: &mut Vec<Id>) {
    match kind {
        Kind::Num(_) | Kind::Text(_) | Kind::Bool(_) | Kind::Nothing | Kind::Name { .. } | Kind::TypeName { .. }
        | Kind::Jump(_) => {}
        Kind::Call { args, callee, .. } => {
            out.extend(args);
            out.extend(callee);
        }
        Kind::Index { base, index } => out.extend([base, index]),
        Kind::Field { base, .. } => out.push(*base),
        Kind::Unary { operand, .. } => out.push(*operand),
        Kind::Binary { left, right, .. } => out.extend([left, right]),
        Kind::Convert { value } | Kind::ExprStatement { value } => out.push(*value),
        Kind::ArrayLit { items } => out.extend(items),
        Kind::QuestShape { params, reward, .. } => {
            out.extend(params.iter().flatten());
            out.extend(reward);
        }
        Kind::Var { dims, init, type_name, .. } => {
            out.extend(dims.iter().flatten());
            out.extend(init);
            out.extend(type_name);
        }
        Kind::Param { type_name, .. } => out.push(*type_name),
        Kind::Chest { fields, .. } => out.extend(fields),
        Kind::Quest { params, reward, body, generics, .. } => {
            out.extend(params);
            out.extend(reward);
            out.extend(body.iter().flatten());
            out.extend(generics);
        }
        Kind::Declare { vars } => out.extend(vars),
        Kind::Assign { target, value, .. } => out.extend([target, value]),
        Kind::Offer { target } => out.push(*target),
        Kind::Echo { value } | Kind::Bestow { value } => out.extend(value),
        Kind::Trial { branches, verdict } => {
            for (test, body) in branches {
                out.push(*test);
                out.extend(body);
            }
            out.extend(verdict.iter().flatten());
        }
        Kind::Head { value, body } => {
            out.push(*value);
            out.extend(body);
        }
        Kind::Hydra { subject, heads, slain } => {
            out.push(*subject);
            out.extend(heads);
            out.extend(slain.iter().flatten());
        }
        Kind::Chrono { target, past, future, day, body } => {
            out.extend([target, past, future]);
            out.extend(day);
            out.extend(body);
        }
        Kind::Hermes { target, source, body } => {
            out.extend([target, source]);
            out.extend(body);
        }
        Kind::Prophecy { condition, body } => {
            out.push(*condition);
            out.extend(body);
        }
    }
}

/// Put something else in the place of every node inside this one.
pub fn change_parts(kind: &mut Kind, change: &mut dyn FnMut(Id) -> Id) {
    change_lists(kind, &mut |list| list.iter_mut().for_each(|id| *id = change(*id)));
}

/// The same, but a single node comes as a list of one and a block or other
/// list as a whole, so that it can also get longer or shorter.
pub fn change_lists(kind: &mut Kind, change: &mut dyn FnMut(&mut Vec<Id>)) {
    fn one(id: &mut Id, change: &mut dyn FnMut(&mut Vec<Id>)) {
        let mut list = vec![*id];
        change(&mut list);
        *id = list[0];
    }
    fn maybe(id: &mut Option<Id>, change: &mut dyn FnMut(&mut Vec<Id>)) {
        if let Some(id) = id {
            one(id, change);
        }
    }
    match kind {
        Kind::Num(_) | Kind::Text(_) | Kind::Bool(_) | Kind::Nothing | Kind::Name { .. } | Kind::TypeName { .. }
        | Kind::Jump(_) => {}
        Kind::Call { args, callee, .. } => {
            change(args);
            maybe(callee, change);
        }
        Kind::Index { base, index } => {
            one(base, change);
            one(index, change);
        }
        Kind::Field { base, .. } => one(base, change),
        Kind::Unary { operand, .. } => one(operand, change),
        Kind::Binary { left, right, .. } => {
            one(left, change);
            one(right, change);
        }
        Kind::Convert { value } | Kind::ExprStatement { value } => one(value, change),
        Kind::ArrayLit { items } => change(items),
        Kind::QuestShape { params, reward, .. } => {
            params.iter_mut().for_each(|params| change(params));
            maybe(reward, change);
        }
        Kind::Var { dims, init, type_name, .. } => {
            dims.iter_mut().for_each(|size| maybe(size, change));
            maybe(init, change);
            maybe(type_name, change);
        }
        Kind::Param { type_name, .. } => one(type_name, change),
        Kind::Chest { fields, .. } => change(fields),
        Kind::Quest { params, reward, body, generics, .. } => {
            change(params);
            maybe(reward, change);
            body.iter_mut().for_each(|body| change(body));
            change(generics);
        }
        Kind::Declare { vars } => change(vars),
        Kind::Assign { target, value, .. } => {
            one(target, change);
            one(value, change);
        }
        Kind::Offer { target } => one(target, change),
        Kind::Echo { value } | Kind::Bestow { value } => maybe(value, change),
        Kind::Trial { branches, verdict } => {
            for (test, body) in branches {
                one(test, change);
                change(body);
            }
            verdict.iter_mut().for_each(|body| change(body));
        }
        Kind::Head { value, body } => {
            one(value, change);
            change(body);
        }
        Kind::Hydra { subject, heads, slain } => {
            one(subject, change);
            change(heads);
            slain.iter_mut().for_each(|body| change(body));
        }
        Kind::Chrono { target, past, future, day, body } => {
            one(target, change);
            one(past, change);
            one(future, change);
            maybe(day, change);
            change(body);
        }
        Kind::Hermes { target, source, body } => {
            one(target, change);
            one(source, change);
            change(body);
        }
        Kind::Prophecy { condition, body } => {
            one(condition, change);
            change(body);
        }
    }
}
