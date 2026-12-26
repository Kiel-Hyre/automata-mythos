//! Parser: turns tokens into a syntax tree (see nodes.rs).
//!
//! There is one method for each part of the language, and it calls the others
//! for what is inside: a block has statements, a statement has expressions.
//!
//! ``is`` remembers everything that was tried at the current token. When none
//! of it fits, that is exactly what could have been there, which is what the
//! messages are made from.

use std::collections::HashMap;
use std::rc::Rc;

use crate::errors::{Code, MythError};
use crate::lexer::{sign_of, Tok, Token};
use crate::library;
use crate::nodes::*;
use crate::text::quoted;
use crate::types::UNKNOWN;

/// Punctuation the parser can add by itself to keep going after an error, so
/// one forgotten semicolon doesn't hide the mistakes that come after it.
const REPAIRS: [Tok; 5] = [Tok::Semicolon, Tok::ClPar, Tok::ClBrack, Tok::ClCurl, Tok::Colon];
const MAX_REPAIRS: usize = 100;

/// How deep things can be inside each other. More would need too much of the
/// memory that calls use, in the compiler and in the browser.
const MAX_DEPTH: u32 = 400;
const MAX_DIMS: usize = 32;
const MAX_PARAMS: usize = 100;

const TIPS: [(Tok, &str); 7] = [
    (Tok::Retrial, "RETRIAL must come right after a TRIAL or RETRIAL block"),
    (Tok::Verdict, "VERDICT must come right after a TRIAL or RETRIAL block"),
    (Tok::Head, "HEAD can only be used inside a HYDRA block, before SLAIN"),
    (Tok::Slain, "SLAIN can only be used once, at the end of a HYDRA block"),
    (Tok::Quest, "A QUEST must be written before OLYMPUS, outside any other block"),
    (Tok::Chest, "A CHEST must be written before OLYMPUS, outside any other block"),
    (Tok::Summon, "SUMMON must be written before OLYMPUS, outside any other block"),
];

/// The operators between two values, with how tightly they bind. NOT is
/// between AND and ==, and the - of a negative number between * and ^.
const OPERATORS: [(Tok, Op, u8); 14] = [
    (Tok::Or, Op::Or, 1), (Tok::And, Op::And, 2),
    (Tok::Eq, Op::Eq, 4), (Tok::Ne, Op::Ne, 4), (Tok::Gt, Op::Gt, 4), (Tok::Gte, Op::Gte, 4),
    (Tok::Lt, Op::Lt, 4), (Tok::Lte, Op::Lte, 4), (Tok::Plus, Op::Add, 5), (Tok::Minus, Op::Sub, 5),
    (Tok::Product, Op::Mul, 6), (Tok::Div, Op::Div, 6), (Tok::Mod, Op::Mod, 6), (Tok::Pow, Op::Pow, 8),
];
const NOT: u8 = 3;
const NEGATIVE: u8 = 7;
const POWER: u8 = 8;

const ASSIGNS: [(Tok, Option<Op>); 7] = [
    (Tok::Assign, None), (Tok::AddAssign, Some(Op::Add)), (Tok::SubAssign, Some(Op::Sub)),
    (Tok::MulAssign, Some(Op::Mul)), (Tok::DivAssign, Some(Op::Div)), (Tok::ModAssign, Some(Op::Mod)),
    (Tok::PowAssign, Some(Op::Pow)),
];

const SIMPLE_TYPES: [Tok; 4] = [Tok::Song, Tok::Gold, Tok::Silver, Tok::Fate];

/// Why the parser stopped halfway
enum Stop {
    Error(MythError),
    /// A missing token was put in its place, so start again
    Again,
}

type Parsed<T> = Result<T, Stop>;

/// A set of kinds of tokens
#[derive(Clone, Copy, PartialEq, Eq)]
struct Set(u128);

impl Set {
    fn of(kinds: &[Tok]) -> Set {
        Set(kinds.iter().fold(0, |set, &kind| set | 1 << kind as u8))
    }

    fn has(self, kind: Tok) -> bool {
        self.0 & (1 << kind as u8) != 0
    }

    fn has_any(self, kinds: &[Tok]) -> bool {
        self.0 & Set::of(kinds).0 != 0
    }
}

struct Parser<'a> {
    tree: &'a mut Tree,
    file: File,
    file_name: Rc<str>,
    tokens: Vec<Token>,
    /// The places in ``tokens`` that the parser added itself
    added: Vec<usize>,
    at: usize,
    wanted: Set,
    /// Where the last < > with what a QUEST gives back ended
    gives_end: usize,
    depth: u32,
    errors: Vec<MythError>,
}

/// Add the tree of one file, or return what is wrong in it.
pub fn parse(tree: &mut Tree, tokens: &[Token], file: File, file_name: &Rc<str>) -> Result<Program, Vec<MythError>> {
    let mut tokens = with_aliases(tokens);
    let last = tokens.last().map_or((1, 1, 0), |t| (t.line, t.col, t.at));
    tokens.push(Token { kind: Tok::End, value: "".into(), line: last.0, col: last.1, at: last.2 });
    let start = tree.nodes.len();
    let mut parser = Parser {
        tree, file, file_name: file_name.clone(), tokens, added: vec![], at: 0, wanted: Set(0),
        gives_end: usize::MAX, depth: 0, errors: vec![],
    };
    loop {
        match parser.program() {
            Ok(program) if parser.errors.is_empty() => {
                let deepest = parser.tree.nodes[start..].iter().find(|node| node.depth > MAX_DEPTH);
                if let Some(place) = deepest.map(|node| (node.line, node.col)) {
                    return Err(vec![parser.error_at(place, TOO_DEEP.into())]);
                }
                return Ok(program);
            }
            Ok(_) => return Err(parser.errors),
            Err(Stop::Error(error)) => {
                parser.errors.push(error);
                return Err(parser.errors);
            }
            Err(Stop::Again) if parser.errors.len() == MAX_REPAIRS => return Err(parser.errors),
            Err(Stop::Again) => {}
        }
        parser.tree.nodes.truncate(start);
        (parser.at, parser.wanted, parser.gives_end, parser.depth) = (0, Set(0), usize::MAX, 0);
    }
}

const TOO_DEEP: &str = "This is nested too deeply to compile. Split up this expression or block";

impl Parser<'_> {
    // Tokens

    fn token(&self) -> &Token {
        &self.tokens[self.at]
    }

    /// Is this the next token? It stays there.
    fn is(&mut self, kind: Tok) -> bool {
        self.wanted.0 |= 1 << kind as u8;
        self.token().kind == kind
    }

    fn is_any(&mut self, kinds: &[Tok]) -> bool {
        self.wanted.0 |= Set::of(kinds).0;
        kinds.contains(&self.token().kind)
    }

    /// Go on to the next token, and return the place and text of this one.
    fn take(&mut self) -> ((u32, u32), Name) {
        self.wanted = Set(0);
        self.at += 1;
        let token = &self.tokens[self.at - 1];
        ((token.line, token.col), token.value.clone())
    }

    /// Take the next token if it is this one.
    fn skip(&mut self, kind: Tok) -> bool {
        let found = self.is(kind);
        if found {
            self.take();
        }
        found
    }

    /// Take the next token, which has to be this one.
    fn need(&mut self, kind: Tok) -> Parsed<((u32, u32), Name)> {
        if self.is(kind) { Ok(self.take()) } else { self.unexpected() }
    }

    fn add(&mut self, place: (u32, u32), kind: Kind) -> Id {
        self.tree.add(place, self.file, kind)
    }

    /// Run a part that can contain itself.
    fn deeper<T>(&mut self, part: impl FnOnce(&mut Self) -> Parsed<T>) -> Parsed<T> {
        if self.depth == MAX_DEPTH {
            return self.stop(TOO_DEEP);
        }
        self.depth += 1;
        let found = part(self);
        self.depth -= 1;
        found
    }

    // Program

    fn program(&mut self) -> Parsed<Program> {
        let mut program = Program::default();
        loop {
            if self.skip(Tok::Semicolon) {
            } else if self.skip(Tok::Summon) {
                let summon = self.summon()?;
                program.summons.push(summon);
            } else if self.skip(Tok::Chest) {
                let chest = self.chest()?;
                program.chests.push(chest);
            } else if self.is(Tok::Quest) {
                let (place, _) = self.take();
                self.global_quest(place, &mut program)?;
            } else if let Some(declared) = self.declaration()? {
                program.globals.extend(self.vars(declared));
            } else if self.skip(Tok::Olympus) {
                program.body = Some(self.block()?);
                self.need(Tok::End)?;
                return Ok(program);
            } else if self.is(Tok::End) {
                return Ok(program);
            } else {
                return self.unexpected();
            }
        }
    }

    /// The names in a declaration
    fn vars(&self, declared: Id) -> Vec<Id> {
        match &self.tree[declared].kind { Kind::Declare { vars } => vars.clone(), _ => vec![] }
    }

    fn summon(&mut self) -> Parsed<Summon> {
        let ((line, col), text) = self.need(Tok::Text)?;
        let name = file_name(&text);
        // One from a folder keeps its whole name, so you can see where it is from
        let mut alias = name.contains('.').then(|| name.clone());
        if self.skip(Tok::As) {
            alias = Some(self.need(Tok::Id)?.1);
        }
        self.need(Tok::Semicolon)?;
        Ok(Summon { line, col, name, alias })
    }

    fn block(&mut self) -> Parsed<Block> {
        self.need(Tok::OpColumn)?;
        let statements = self.statements()?;
        self.need(Tok::ClColumn)?;
        Ok(statements)
    }

    // CHEST and QUEST

    fn chest(&mut self) -> Parsed<Id> {
        let (place, name) = self.need(Tok::Id)?;
        self.need(Tok::OpColumn)?;
        let mut fields = vec![];
        loop {
            if self.skip(Tok::Semicolon) {
            } else if let Some(declared) = self.declaration()? {
                fields.extend(self.vars(declared));
            } else {
                self.need(Tok::ClColumn)?;
                return Ok(self.add(place, Kind::Chest { name, fields, info: UNKNOWN }));
            }
        }
    }

    /// QUEST add(GOLD a) |<| ... |>|, or the variable QUEST<GOLD> how = add;
    fn global_quest(&mut self, start: (u32, u32), program: &mut Program) -> Parsed<()> {
        if self.is(Tok::Lt) {
            let declared = self.holders(start)?;
            program.globals.extend(self.vars(declared));
            return Ok(());
        }
        let (place, name) = self.need(Tok::Id)?;
        let mut generics = vec![];
        if self.skip(Tok::Lt) {
            loop {
                let (place, name) = self.need(Tok::Id)?;
                generics.push(self.add(place, Kind::TypeName { name }));
                if !self.skip(Tok::Comma) {
                    break;
                }
            }
            self.need(Tok::Gt)?;
            self.need(Tok::OpPar)?;
        } else if !self.skip(Tok::OpPar) {
            let declared = self.holders_from(start, (None, 0), Some((place, name)))?;
            program.globals.extend(self.vars(declared));
            return Ok(());
        }
        let params = self.parameters()?;
        self.need(Tok::ClPar)?;
        let (reward, reward_dims) = if self.skip(Tok::Reward) { self.given()? } else { (None, 0) };
        let body = if generics.is_empty() && self.skip(Tok::Semicolon) { None } else { Some(self.block()?) };
        let quest = self.add(place, Kind::Quest { name, params, reward, reward_dims, body, generics, info: None });
        program.quests.push(quest);
        Ok(())
    }

    fn parameters(&mut self) -> Parsed<Vec<Id>> {
        let mut found = vec![];
        if self.is(Tok::Quest) | self.is_type() {
            found.push(self.deeper(Self::parameter)?);
            while self.skip(Tok::Comma) {
                if found.len() == MAX_PARAMS {
                    return self.stop(format!("A QUEST can have {MAX_PARAMS} parameters at most"));
                }
                found.push(self.deeper(Self::parameter)?);
            }
        }
        Ok(found)
    }

    fn parameter(&mut self) -> Parsed<Id> {
        if self.is(Tok::Quest) {
            let (start, _) = self.take();
            let (reward, reward_dims) = if self.is(Tok::Lt) { self.gives()? } else { (None, 0) };
            let (place, name) = self.need(Tok::Id)?;
            self.need(Tok::OpPar)?;
            let params = Some(self.parameters()?);
            self.need(Tok::ClPar)?;
            let type_name = self.add(start, Kind::QuestShape { params, reward, reward_dims });
            return Ok(self.add(place, Kind::Param { type_name, name, dims: 0, symbol: None }));
        }
        let type_name = self.data_type()?;
        let (place, name) = self.need(Tok::Id)?;
        let dims = self.empty_dims()?;
        Ok(self.add(place, Kind::Param { type_name, name, dims, symbol: None }))
    }

    fn empty_dims(&mut self) -> Parsed<usize> {
        let mut found = 0;
        while self.skip(Tok::OpBrack) {
            self.need(Tok::ClBrack)?;
            found += 1;
            self.check_dims(found)?;
        }
        Ok(found)
    }

    fn check_dims(&mut self, found: usize) -> Parsed<()> {
        if found <= MAX_DIMS { Ok(()) } else { self.stop(format!("An array can't be more than {MAX_DIMS} arrays deep")) }
    }

    /// The < > in QUEST<GOLD>
    fn gives(&mut self) -> Parsed<(Option<Id>, usize)> {
        self.need(Tok::Lt)?;
        let found = self.given()?;
        self.need(Tok::Gt)?;
        self.gives_end = self.at;
        Ok(found)
    }

    /// The type of a REWARD
    fn given(&mut self) -> Parsed<(Option<Id>, usize)> {
        if self.is(Tok::Quest) {
            return self.deeper(|parser| {
                let (start, _) = parser.take();
                let (reward, reward_dims) = if parser.is(Tok::Lt) { parser.gives()? } else { (None, 0) };
                parser.need(Tok::OpPar)?;
                let params = Some(parser.parameters()?);
                parser.need(Tok::ClPar)?;
                Ok((Some(parser.add(start, Kind::QuestShape { params, reward, reward_dims })), 0))
            });
        }
        let type_name = self.data_type()?;
        Ok((Some(type_name), self.empty_dims()?))
    }

    // Declarations

    fn is_type(&mut self) -> bool {
        self.is_any(&SIMPLE_TYPES) | self.is(Tok::Id)
    }

    fn data_type(&mut self) -> Parsed<Id> {
        if !self.is_type() {
            return self.unexpected();
        }
        let (place, name) = self.take();
        Ok(self.add(place, Kind::TypeName { name }))
    }

    /// GOLD a = 1, b; or nothing when something else starts here.
    fn declaration(&mut self) -> Parsed<Option<Id>> {
        if self.skip(Tok::Pandora) {
            let declared = if self.is(Tok::Quest) {
                let (start, _) = self.take();
                self.holders(start)?
            } else {
                let type_name = self.data_type()?;
                self.variables(type_name, None)?
            };
            for id in self.vars(declared) {
                if let Kind::Var { constant, .. } = &mut self.tree[id].kind {
                    *constant = true;
                }
            }
            return Ok(Some(declared));
        }
        if self.is(Tok::Quest) {
            let (start, _) = self.take();
            return Ok(Some(self.holders(start)?));
        }
        if self.is_type() {
            let type_name = self.data_type()?;
            return Ok(Some(self.variables(type_name, None)?));
        }
        Ok(None)
    }

    /// The rest of GOLD a = 1, b; after its type. ``first`` is the first name
    /// when that was needed to know that this is a declaration.
    fn variables(&mut self, type_name: Id, first: Option<((u32, u32), Name)>) -> Parsed<Id> {
        let place = self.tree.place(type_name);
        let vars = self.names(first, |_| type_name)?;
        Ok(self.add(place, Kind::Declare { vars }))
    }

    /// QUEST<GOLD> a = x, b = y; after QUEST
    fn holders(&mut self, start: (u32, u32)) -> Parsed<Id> {
        let gives = if self.is(Tok::Lt) { self.gives()? } else { (None, 0) };
        self.holders_from(start, gives, None)
    }

    fn holders_from(&mut self, start: (u32, u32), gives: (Option<Id>, usize), first: Option<((u32, u32), Name)>) -> Parsed<Id> {
        let vars = self.names(first, |parser| {
            parser.add(start, Kind::QuestShape { params: None, reward: gives.0, reward_dims: gives.1 })
        })?;
        Ok(self.add(start, Kind::Declare { vars }))
    }

    fn names(&mut self, mut first: Option<((u32, u32), Name)>, mut type_name: impl FnMut(&mut Self) -> Id) -> Parsed<Vec<Id>> {
        let mut vars = vec![];
        loop {
            let (place, name) = match first.take() { Some(first) => first, None => self.need(Tok::Id)? };
            let (dims, init) = self.value_of_variable()?;
            let type_name = Some(type_name(self));
            vars.push(self.add(place, Kind::Var { name, dims, init, type_name, constant: false, symbol: None }));
            if !self.skip(Tok::Comma) {
                break;
            }
        }
        self.need(Tok::Semicolon)?;
        Ok(vars)
    }

    /// The sizes and the value behind a new name
    fn value_of_variable(&mut self) -> Parsed<(Vec<Option<Id>>, Option<Id>)> {
        if self.skip(Tok::Assign) {
            return Ok((vec![], Some(self.expression()?)));
        }
        let mut dims = vec![];
        if !self.is(Tok::OpBrack) {
            return Ok((dims, None));
        }
        self.take();
        let is_open = self.skip(Tok::ClBrack);
        if is_open {
            // GOLD a[] = {1, 2}; or GOLD a[] = other;
            dims.push(None);
            if self.skip(Tok::Assign) {
                let init = if self.is(Tok::OpCurl) { self.array_literal()? } else { self.expression()? };
                return Ok((dims, Some(init)));
            }
            self.need(Tok::OpBrack)?;
            if self.skip(Tok::ClBrack) {
                dims.push(None);
                while self.skip(Tok::OpBrack) {
                    self.need(Tok::ClBrack)?;
                    dims.push(None);
                    self.check_dims(dims.len())?;
                }
                self.need(Tok::Assign)?;
                return Ok((dims, Some(self.expression()?)));
            }
        }
        loop {
            dims.push(Some(self.expression()?));
            self.need(Tok::ClBrack)?;
            self.check_dims(dims.len())?;
            if !self.skip(Tok::OpBrack) {
                break;
            }
        }
        if self.skip(Tok::Assign) {
            return Ok((dims, Some(self.array_literal()?)));
        }
        if is_open {
            return self.unexpected();
        }
        Ok((dims, None))
    }

    fn array_literal(&mut self) -> Parsed<Id> {
        self.deeper(|parser| {
            let (place, _) = parser.need(Tok::OpCurl)?;
            let mut items = vec![];
            if !parser.skip(Tok::ClCurl) {
                loop {
                    items.push(if parser.is(Tok::OpCurl) { parser.array_literal()? } else { parser.expression()? });
                    if !parser.skip(Tok::Comma) {
                        break;
                    }
                }
                parser.need(Tok::ClCurl)?;
            }
            Ok(parser.add(place, Kind::ArrayLit { items }))
        })
    }

    // Statements

    /// Every statement until something that isn't one
    fn statements(&mut self) -> Parsed<Block> {
        let mut found = vec![];
        loop {
            if self.skip(Tok::Semicolon) {
                continue;
            }
            match self.deeper(Self::statement)? {
                Some(statement) => found.push(statement),
                None => return Ok(found),
            }
        }
    }

    fn statement(&mut self) -> Parsed<Option<Id>> {
        const WORDS: [Tok; 10] = [Tok::Trial, Tok::Hydra, Tok::Chrono, Tok::Hermes, Tok::Prophecy, Tok::Offer,
            Tok::Echo, Tok::Stop, Tok::Skip, Tok::Chop];
        if self.is_any(&WORDS) {
            let word = self.token().kind;
            let (place, _) = self.take();
            let kind = match word {
                Tok::Trial => self.trial()?,
                Tok::Hydra => self.hydra()?,
                Tok::Chrono => self.chrono()?,
                Tok::Hermes => self.hermes()?,
                Tok::Prophecy => self.prophecy()?,
                Tok::Offer => self.offer()?,
                Tok::Echo => self.echo()?,
                _ => self.jump(word)?,
            };
            return Ok(Some(self.add(place, kind)));
        }
        if self.is(Tok::Bestow) {
            let (place, _) = self.take();
            let value = if self.is(Tok::Semicolon) { None } else { Some(self.expression()?) };
            self.need(Tok::Semicolon)?;
            return Ok(Some(self.add(place, Kind::Bestow { value })));
        }
        // Hero zeus; starts like zeus.hit(); and GOLD a; starts like GOLD(a);
        if self.is_type() {
            let kind = self.token().kind;
            let (place, name) = self.take();
            if self.is(Tok::Id) {
                let type_name = self.add(place, Kind::TypeName { name });
                return Ok(Some(self.variables(type_name, None)?));
            }
            let target = self.place_from(kind, place, name)?;
            return Ok(Some(self.assignment(target)?));
        }
        if let Some(declared) = self.declaration()? {
            return Ok(Some(declared));
        }
        if self.is_any(&[Tok::Gemini, Tok::Oracle]) {
            let target = self.place()?;
            return Ok(Some(self.assignment(target)?));
        }
        if !self.is_value() {
            return Ok(None);
        }
        let value = self.expression()?;
        Ok(Some(self.expression_statement(value)?))
    }

    /// a += 1; or a.hit(); from behind the a or a.hit()
    fn assignment(&mut self, target: Id) -> Parsed<Id> {
        for (kind, op) in ASSIGNS {
            if self.is(kind) {
                let (place, _) = self.take();
                let value = self.expression()?;
                self.need(Tok::Semicolon)?;
                return Ok(self.add(place, Kind::Assign { target, op, value }));
            }
        }
        let value = self.operators(target, 0)?;
        self.expression_statement(value)
    }

    fn expression_statement(&mut self, value: Id) -> Parsed<Id> {
        self.need(Tok::Semicolon)?;
        let place = self.tree.place(value);
        Ok(self.add(place, Kind::ExprStatement { value }))
    }

    fn offer(&mut self) -> Parsed<Kind> {
        self.need(Tok::OpPar)?;
        let target = self.place()?;
        self.need(Tok::ClPar)?;
        self.need(Tok::Semicolon)?;
        Ok(Kind::Offer { target })
    }

    fn echo(&mut self) -> Parsed<Kind> {
        self.need(Tok::OpPar)?;
        let value = if self.is(Tok::ClPar) { None } else { Some(self.expression()?) };
        self.need(Tok::ClPar)?;
        self.need(Tok::Semicolon)?;
        Ok(Kind::Echo { value })
    }

    fn jump(&mut self, word: Tok) -> Parsed<Kind> {
        let word = match word {
            Tok::Stop => Jump::Stop,
            Tok::Skip => Jump::Skip,
            _ => Jump::Chop,
        };
        self.need(Tok::Semicolon)?;
        Ok(Kind::Jump(word))
    }

    /// The condition between ( )
    fn condition(&mut self) -> Parsed<Id> {
        self.need(Tok::OpPar)?;
        let found = self.expression()?;
        self.need(Tok::ClPar)?;
        Ok(found)
    }

    fn trial(&mut self) -> Parsed<Kind> {
        let mut branches = vec![(self.condition()?, self.block()?)];
        while self.skip(Tok::Retrial) {
            branches.push((self.condition()?, self.block()?));
        }
        let verdict = if self.skip(Tok::Verdict) { Some(self.block()?) } else { None };
        Ok(Kind::Trial { branches, verdict })
    }

    fn hydra(&mut self) -> Parsed<Kind> {
        let subject = self.condition()?;
        self.need(Tok::OpColumn)?;
        while self.skip(Tok::Semicolon) {}
        let mut heads = vec![];
        while self.is(Tok::Head) {
            let (place, _) = self.take();
            let value = self.condition()?;
            self.need(Tok::Colon)?;
            let body = self.statements()?;
            heads.push(self.add(place, Kind::Head { value, body }));
        }
        let mut slain = None;
        if self.skip(Tok::Slain) {
            self.need(Tok::Colon)?;
            slain = Some(self.statements()?);
        }
        self.need(Tok::ClColumn)?;
        Ok(Kind::Hydra { subject, heads, slain })
    }

    fn chrono(&mut self) -> Parsed<Kind> {
        self.need(Tok::OpPar)?;
        let target = self.loop_target()?;
        self.need(Tok::Past)?;
        let past = self.expression()?;
        self.need(Tok::Future)?;
        let future = self.expression()?;
        let day = if self.skip(Tok::Day) { Some(self.expression()?) } else { None };
        self.need(Tok::ClPar)?;
        let body = self.block()?;
        Ok(Kind::Chrono { target, past, future, day, body })
    }

    fn hermes(&mut self) -> Parsed<Kind> {
        self.need(Tok::OpPar)?;
        let target = self.loop_target()?;
        self.need(Tok::In)?;
        let source = self.expression()?;
        self.need(Tok::ClPar)?;
        let body = self.block()?;
        Ok(Kind::Hermes { target, source, body })
    }

    fn prophecy(&mut self) -> Parsed<Kind> {
        let condition = self.condition()?;
        let body = self.block()?;
        Ok(Kind::Prophecy { condition, body })
    }

    /// GOLD i for a new name, or a place that exists
    fn loop_target(&mut self) -> Parsed<Id> {
        if !self.is_type() {
            return self.place();
        }
        let kind = self.token().kind;
        let (place, name) = self.take();
        if !self.is(Tok::Id) {
            return self.place_from(kind, place, name);
        }
        let type_name = Some(self.add(place, Kind::TypeName { name }));
        let (place, name) = self.take();
        Ok(self.add(place, Kind::Var { name, dims: vec![], init: None, type_name, constant: false, symbol: None }))
    }

    // Expressions

    fn expression(&mut self) -> Parsed<Id> {
        self.tighter(0)
    }

    /// An expression with only operators that bind at least this tightly.
    fn tighter(&mut self, least: u8) -> Parsed<Id> {
        self.deeper(|parser| {
            let left = parser.value()?;
            parser.operators(left, least)
        })
    }

    /// Everything after the first value of an expression
    fn operators(&mut self, mut left: Id, least: u8) -> Parsed<Id> {
        loop {
            let mut found = None;
            for (kind, op, binds) in OPERATORS {
                if self.is(kind) {
                    found = Some((op, binds));
                }
            }
            let Some((op, binds)) = found.filter(|(_, binds)| *binds >= least) else {
                return Ok(left);
            };
            let (place, _) = self.take();
            // 2 ^ 3 ^ 2 starts with the last one, the others with the first
            let right = self.tighter(if binds == POWER { binds } else { binds + 1 })?;
            left = self.add(place, Kind::Binary { op, left, right });
        }
    }

    /// Can the next token be the start of an expression?
    fn is_value(&mut self) -> bool {
        self.is_any(&[Tok::OpPar, Tok::Not, Tok::Minus, Tok::Num, Tok::Text, Tok::Bool, Tok::None])
            | self.is_place()
    }

    fn is_place(&mut self) -> bool {
        self.is_type() | self.is_any(&[Tok::Gemini, Tok::Oracle])
    }

    fn value(&mut self) -> Parsed<Id> {
        if !self.is_value() {
            return self.unexpected();
        }
        if self.is_place() {
            return self.place();
        }
        let kind = self.token().kind;
        let (place, text) = self.take();
        let found = match kind {
            Tok::OpPar => {
                let inside = self.expression()?;
                self.need(Tok::ClPar)?;
                return Ok(inside);
            }
            Tok::Not => Kind::Unary { op: Op::Not, operand: self.tighter(NOT + 1)? },
            Tok::Minus => Kind::Unary { op: Op::Sub, operand: self.tighter(NEGATIVE + 1)? },
            Tok::Num => Kind::Num(text),
            Tok::Text => Kind::Text(unescape(&text)),
            Tok::Bool => Kind::Bool(&*text == "BLESSED"),
            _ => Kind::Nothing,
        };
        Ok(self.add(place, found))
    }

    /// Something that can be written to, or called: a, a[1], a.b, a.hit(2)
    fn place(&mut self) -> Parsed<Id> {
        if !self.is_place() {
            return self.unexpected();
        }
        let kind = self.token().kind;
        let (place, name) = self.take();
        self.place_from(kind, place, name)
    }

    fn place_from(&mut self, kind: Tok, place: (u32, u32), name: Name) -> Parsed<Id> {
        let mut found = if kind != Tok::Id {
            let args = vec![self.condition()?];
            self.add(place, Kind::Call { name, args, target: None, callee: None })
        } else if self.skip(Tok::OpPar) {
            let args = self.arguments()?;
            self.add(place, Kind::Call { name, args, target: None, callee: None })
        } else {
            self.add(place, Kind::Name { name, symbol: None, quest: None })
        };
        loop {
            if self.is(Tok::OpBrack) {
                let (place, _) = self.take();
                let index = self.expression()?;
                self.need(Tok::ClBrack)?;
                found = self.add(place, Kind::Index { base: found, index });
            } else if self.skip(Tok::Dot) {
                let (place, name) = self.need(Tok::Id)?;
                let is_call = self.skip(Tok::OpPar);
                let args = if is_call { self.arguments()? } else { vec![] };
                found = self.add(place, Kind::Field { base: found, name: name.clone() });
                if is_call {
                    found = self.add(place, Kind::Call { name, args, target: None, callee: Some(found) });
                }
            } else {
                return Ok(found);
            }
        }
    }

    /// The values of a call, and the ) after them
    fn arguments(&mut self) -> Parsed<Vec<Id>> {
        let mut found = vec![];
        if self.skip(Tok::ClPar) {
            return Ok(found);
        }
        loop {
            found.push(self.expression()?);
            if !self.skip(Tok::Comma) {
                self.need(Tok::ClPar)?;
                return Ok(found);
            }
        }
    }

    // Errors

    fn error_at(&self, (line, col): (u32, u32), message: String) -> MythError {
        MythError { code: Code::Syntax, file: self.file_name.clone(), line, col, message }
    }

    /// Stop at the current token.
    fn stop<T>(&self, message: impl Into<String>) -> Parsed<T> {
        let place = (self.token().line, self.token().col);
        Err(Stop::Error(self.error_at(place, message.into())))
    }

    /// Report the current token, then add what was missing or give up.
    fn unexpected<T>(&mut self) -> Parsed<T> {
        let (at, wanted) = (self.at, self.wanted);
        let token = self.tokens[at].clone();
        let is_end = token.kind == Tok::End;
        // The last real token, and the place right after it
        let last = (0..at).rev().find(|i| !self.added.contains(i)).map(|i| self.tokens[i].clone());
        let after = last.as_ref().map_or((1, 1), |t| (t.line, t.col + t.value.chars().count() as u32));
        let before = |back: usize| at.checked_sub(back).map(|i| &self.tokens[i]);
        let was = |back: usize, kind: Tok| before(back).is_some_and(|token| token.kind == kind);
        let gave = at > 0 && self.gives_end == at - 1 && was(1, Tok::Id);

        if matches!(token.kind, Tok::OpPar | Tok::Lt) {
            if was(1, Tok::Id) && was(2, Tok::Quest) {
                let place = before(2).map(|quest| (quest.line, quest.col)).unwrap();
                return Err(Stop::Error(self.error_at(place, tip_for(Tok::Quest).unwrap().into())));
            }
            if gave {
                let name = before(1).unwrap();
                return Err(Stop::Error(self.error_at((name.line, name.col), format!(
                    "A new QUEST says what it gives back at the end, like QUEST {0}() REWARD GOLD. \
                    QUEST<GOLD> {0} = other; is for one that exists", name.value))));
            }
            if wanted.has(Tok::Dot) {
                return self.stop("Only a name can be called, like add(2, 3). Give this QUEST a \
                    name first, like QUEST other = ...;");
            }
        }
        if !is_end {
            if wanted == Set::of(&[Tok::OpPar]) && was(1, Tok::Id) && (gave || was(2, Tok::Quest)) {
                let name = &before(1).unwrap().value;
                return self.stop(format!("Say what {} takes between ( ), like {name}(GOLD n)", quoted(name)));
            }
            if wanted == Set::of(&[Tok::Id]) && was(1, Tok::Lt) && was(2, Tok::Id) && was(3, Tok::Quest) {
                return self.stop("Between these < > goes a new name that can be any type, like T. What a \
                    QUEST gives back comes at the end, like REWARD GOLD");
            }
            if token.kind == Tok::Reward && wanted == Set::of(&[Tok::Comma, Tok::ClPar]) {
                return self.stop("For a QUEST in a parameter, write what it gives back between < >, \
                    like QUEST<GOLD> how(GOLD n)");
            }
            if token.kind == Tok::OpCurl && !wanted.has_any(&[Tok::OpColumn, Tok::ClColumn, Tok::Olympus]) {
                return self.stop("{ } can only fill an array where it gets its name, like \
                    GOLD list[] = {1, 2};");
            }
            if wanted == Set::of(&[Tok::ClBrack]) && last.as_ref().is_some_and(|last| last.kind == Tok::OpBrack) {
                return self.stop("Any size fits here, so leave it out and write []");
            }
        }

        // Where a block could end, nothing is missing: the token is just wrong.
        let mut missing = None;
        if !wanted.has_any(&[Tok::ClColumn, Tok::Olympus, Tok::End]) {
            missing = REPAIRS.into_iter().find(|&kind| wanted.has(kind));
        }
        if is_end {
            let message = match missing {
                Some(kind) => format!("Missing '{}' at the end of the program", sign_of(kind)),
                None => "The program ended too early. Is a block missing its '|>|'?".into(),
            };
            return Err(Stop::Error(self.error_at(after, message)));
        }
        let Some(kind) = missing else {
            return self.stop(self.explain(&token));
        };
        let behind = last.as_ref().map_or("", |last| &last.value);
        self.errors.push(self.error_at(after, format!("Missing '{}' after {}", sign_of(kind), quoted(behind))));
        self.tokens.insert(at, Token { kind, value: sign_of(kind).into(), line: after.0, col: after.1, at: 0 });
        self.added.push(at);
        Err(Stop::Again)
    }

    fn explain(&self, token: &Token) -> String {
        let wanted = self.wanted;
        let found = quoted(&token.value);
        if wanted == Set::of(&[Tok::End]) {
            return format!("Nothing can come after the OLYMPUS block, but found {found}");
        }
        if let Some(tip) = tip_for(token.kind) {
            return tip.into();
        }
        if wanted.has(Tok::Olympus) {
            if token.kind == Tok::OpColumn {
                return "OLYMPUS keyword is missing before '|<|'".into();
            }
            return format!("{found} can't be used here. Only declarations, CHESTs, \
                QUESTs and SUMMONs can come before the OLYMPUS block");
        }
        if wanted == Set::of(&[Tok::Text]) {
            return "SUMMON needs the name of a file, like SUMMON \"basics\";".into();
        }
        let just_read = self.just_read();
        for word in ["++", "--"] {
            if just_read.contains(word) {
                return format!("Mythos has no {word}. Write x {}= 1; instead", &word[..1]);
            }
        }
        if wanted.has(Tok::Num) && !wanted.has(Tok::ClColumn) {
            return format!("Expected a value but found {found}");
        }
        if wanted.has(Tok::Id) && wanted.0 & !Set::of(&[Tok::Id, Tok::OpPar]).0 == 0 {
            let reserved = if token.kind.is_reserved() { ", which is a reserved word" } else { "" };
            return format!("Expected a name but found {found}{reserved}");
        }
        if wanted == Set::of(&[Tok::OpColumn]) {
            return format!("Expected '|<|' to open a block but found {found}");
        }
        if wanted == Set::of(&[Tok::OpCurl]) {
            return "With a size, the values go in { }. To use another array, leave \
                the size out: GOLD a[] = other;".into();
        }
        if wanted == Set::of(&[Tok::OpPar]) {
            return format!("Expected '(' but found {found}");
        }
        format!("Unexpected {found}")
    }

    /// The last three characters up to and with the current token
    fn just_read(&self) -> String {
        let (mut last, mut value) = (vec![], &self.token().value);
        for (i, token) in self.tokens[..=self.at].iter().enumerate().rev() {
            // One that was added had the token after it read already
            if !self.added.contains(&i) {
                value = &token.value;
            }
            last.extend(value.chars().rev());
            if last.len() >= 3 {
                break;
            }
        }
        last.into_iter().take(3).rev().collect()
    }
}

fn tip_for(kind: Tok) -> Option<&'static str> {
    TIPS.iter().find(|(word, _)| *word == kind).map(|(_, tip)| *tip)
}

/// After SUMMON "arena" AS a; the three tokens of a.hit become one name, so
/// that it fits wherever a name does: a.hit(), a.total and a.Hero hero; The
/// same goes for std.files.read, which is the name of a file and what is in it.
fn with_aliases(tokens: &[Token]) -> Vec<Token> {
    let mut starts: HashMap<Name, Vec<Vec<Name>>> = HashMap::new();
    let mut start = |names: Vec<Name>| starts.entry(names[0].clone()).or_default().push(names);
    library::names().filter(|name| name.contains('.')).for_each(|name| start(names_in(name)));
    for part in tokens.windows(4) {
        if part[0].kind == Tok::Summon && part[1].kind == Tok::Text {
            if part[2].kind == Tok::As {
                start(vec![part[3].value.clone()]);
            } else {
                let names = names_in(&file_name(&part[1].value));
                if names.len() > 1 {
                    start(names);
                }
            }
        }
    }
    let mut found: Vec<Token> = Vec::with_capacity(tokens.len());
    let mut at = 0;
    while at < tokens.len() {
        let mut size = 1;
        if tokens[at].kind == Tok::Id && !(at > 0 && tokens[at - 1].kind == Tok::Dot) {
            for names in starts.get(&tokens[at].value).into_iter().flatten() {
                // The names of the file, and the one that is wanted from it
                let long = 2 * names.len() + 1;
                let fits = |parts: &[Token]| parts.iter().enumerate().all(|(i, part)| match i % 2 {
                    1 => part.kind == Tok::Dot,
                    _ if i + 1 == long => part.kind == Tok::Id,
                    _ => part.value == names[i / 2],
                });
                if tokens.get(at..at + long).is_some_and(fits) {
                    size = size.max(long);
                }
            }
        }
        let mut token = tokens[at].clone();
        if size > 1 {
            token.value = tokens[at..at + size].iter().map(|part| &*part.value).collect::<String>().into();
        }
        found.push(token);
        at += size;
    }
    found
}

fn names_in(file: &str) -> Vec<Name> {
    file.split('.').map(Name::from).collect()
}

/// SUMMON "heroes"; and SUMMON "heroes.myth"; mean the same, and so do
/// "monsters.sea" and "monsters/sea".
pub fn file_name(text: &str) -> Name {
    let text = &text[1..text.len() - 1];
    let text = text.strip_suffix(".myth").unwrap_or(text);
    let mut name = String::new();
    for c in text.chars() {
        let is_folder = c == '/' || c == '\\';
        if !is_folder {
            name.push(c);
        } else if !name.ends_with('/') {
            name.push('/');
        }
    }
    name.replace('/', ".").trim_matches('.').into()
}

fn unescape(text: &str) -> Name {
    let mut out = String::new();
    let mut letters = text[1..text.len() - 1].chars();
    while let Some(c) = letters.next() {
        out.push(match c {
            '\\' => match letters.next() {
                Some('n') => '\n',
                Some('t') => '\t',
                other => other.unwrap_or('\\'),
            },
            c => c,
        });
    }
    out.into()
}
