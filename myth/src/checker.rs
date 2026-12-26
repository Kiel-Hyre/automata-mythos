//! Checker: gives every name and value in the syntax tree a meaning and a
//! type, and reports programs that are well formed but don't make sense.

use std::collections::{BTreeSet, HashMap, HashSet, VecDeque};

use crate::errors::{Code, MythError};
use crate::library::{self, BASICS, NATIVE};
use crate::nodes::*;
use crate::text::{closest, path_of, quoted};
use crate::types::*;

pub const MAX_GOLD: u64 = i64::MAX as u64;
/// Of one QUEST with a <T>
const MAX_COPIES: usize = 50;
const MAX_CHESTS: usize = 100;

/// GOLD(x) and the others, with what they can convert
fn conversions(wanted: Type) -> &'static [Type] {
    match wanted {
        GOLD | SILVER => &[SONG, GOLD, SILVER],
        SONG => &[SONG, GOLD, SILVER, FATE],
        _ => &[SONG, FATE],
    }
}

/// A variable, parameter or constant
pub struct Symbol {
    pub name: Name,
    pub node: Id,
    pub ty: Type,
    pub constant: bool,
    pub is_global: bool,
    pub file: File,
    /// By the CHRONO that declares it
    is_counted: bool,
    // For the linter
    /// The one of an outer block with this name
    pub hides: Option<Sym>,
    pub reads: i64,
    pub writes: i64,
    pub is_loop: bool,
}

#[derive(Clone)]
pub struct QuestInfo {
    pub node: Id,
    pub ty: Type,
    pub params: Vec<Type>,
    pub reward: Type,
    pub is_called: bool,
    // For a QUEST with a <T>, which is copied for each type that T gets
    pub generics: Vec<Name>,
    /// The tree before it was checked, to make copies of
    source: Option<Id>,
    pub copies: Vec<(Vec<Type>, QuestId)>,
    /// For a copy: each T with its type
    pub bound: Vec<(Name, Type)>,
    /// For a copy: what it was copied from
    origin: Option<QuestId>,
    /// For a copy: where the first call is that needs it
    asked: (File, u32),
}

/// One file of the program
pub struct Source {
    pub name: Name,
    pub is_library: bool,
    pub summons: Vec<Summon>,
}

/// What stands outside every block
#[derive(Clone, Copy, PartialEq)]
pub enum Outside {
    Node(Id),
    /// One of NATIVE
    BuiltIn,
}

/// What a name or call turned out to be. Wrong is after an error.
enum Found {
    Symbol(Sym),
    Quest(QuestId),
    /// A variable or field that holds a QUEST of this type
    Holder(Type),
    BuiltIn,
    Wrong,
}

/// Where a CHEST or an array gets another name, see check_pandoras
struct Handed {
    owner: Id,
    /// None when it is out of sight from there on
    target: Option<Id>,
    value: Id,
    file: File,
}

pub struct Checker<'a> {
    pub tree: &'a mut Tree,
    pub program: Program,
    /// In the order they are needed, so the main file comes last
    pub files: Vec<Source>,
    /// The text of every file of the project, for telling where something is
    project: &'a [(Name, String)],
    pub types: Types,
    pub symbols: Vec<Symbol>,
    pub quests: Vec<QuestInfo>,
    pub errors: Vec<MythError>,

    // What each file can use. Without AS, that is everything in a file by its own name
    pub opened: Vec<BTreeSet<Name>>,
    /// The short names, and the one that a file has when it has more is the first
    aliases: Vec<Vec<(Name, Name)>>,
    /// The names outside every block, in order, with where they are
    names: Vec<Name>,
    pub places: HashMap<Name, Vec<(File, Outside)>>,

    /// The one being checked
    file: File,
    type_names: HashMap<Id, Type>,
    /// The names inside each block around this place
    scopes: Vec<HashMap<Name, Sym>>,
    /// The QUEST being checked, None in OLYMPUS
    quest: Option<QuestId>,
    /// What each T means in it
    bound: Vec<(Name, Type)>,
    /// The copy being checked
    copy: Option<QuestId>,
    /// Copies that still have to be checked
    waiting: VecDeque<QuestId>,
    /// The loops and HYDRAs around this place
    inside: Vec<Inside>,
    /// A name that can stand for a QUEST, see quest_or
    quest_fits: Option<Id>,
    /// Each QUEST that a variable can hold
    kept: Vec<QuestId>,
    /// What is given to those: which value, itself, the type and the file
    given: Vec<(usize, Id, Type, File)>,
    handed: Vec<Handed>,
    /// What owns it -> the node that changes something in it
    changed: HashMap<Id, Id>,

    // For the linter
    /// Every QUEST, without the copies
    pub written: Vec<Id>,
    /// The symbols that aren't in a copy
    pub seen: Vec<Sym>,
    pub used_chests: HashSet<Type>,
    /// A file, and one that it needed something from
    pub used_files: HashSet<(File, File)>,
}

#[derive(Clone, Copy, PartialEq)]
enum Inside { Loop, Hydra }

impl<'a> Checker<'a> {
    /// Look at a program with everything it SUMMONs. ``program`` has the parts
    /// of every file.
    pub fn new(tree: &'a mut Tree, program: Program, files: Vec<Source>, project: &'a [(Name, String)]) -> Self {
        let mut aliases = vec![];
        let mut opened = vec![];
        for file in &files {
            opened.push(file.summons.iter().filter(|s| s.alias.is_none()).map(|s| s.name.clone()).collect());
            // When two have the same short name, the first one keeps it
            let mut found: Vec<(Name, Name)> = vec![];
            for summon in file.summons.iter().rev() {
                let Some(alias) = &summon.alias else { continue };
                match found.iter_mut().find(|(name, _)| name == alias) {
                    Some(other) => other.1 = summon.name.clone(),
                    None => found.push((alias.clone(), summon.name.clone())),
                }
            }
            aliases.push(found);
        }
        Checker {
            file: files.len() - 1, written: program.quests.clone(), tree, program, files, project,
            types: Types::default(), symbols: vec![], quests: vec![], errors: vec![], opened, aliases,
            names: vec![], places: HashMap::new(), type_names: HashMap::new(), scopes: vec![], quest: None,
            bound: vec![], copy: None, waiting: VecDeque::new(), inside: vec![], quest_fits: None, kept: vec![],
            given: vec![], handed: vec![], changed: HashMap::new(), seen: vec![], used_chests: HashSet::new(),
            used_files: HashSet::new(),
        }
    }

    pub fn main(&self) -> File {
        self.files.len() - 1
    }

    pub fn path(&self, file: File) -> String {
        path_of(&self.files[file].name)
    }

    fn error(&mut self, id: Id, message: impl Into<String>) -> Type {
        let (line, col) = self.tree.place(id);
        self.error_at((line, col), message)
    }

    fn error_at(&mut self, (line, col): (u32, u32), message: impl Into<String>) -> Type {
        let (mut message, name) = (message.into(), self.files[self.file].name.clone());
        if let Some(copy) = self.copy {
            // A mistake for every type was already found without a copy
            if self.errors.iter().any(|e| e.file == name && (e.line, e.col) == (line, col)) {
                return UNKNOWN;
            }
            let (file, asked) = self.quests[copy].asked;
            let place = if file == self.file { String::new() } else { format!(" in {}", self.path(file)) };
            let types: Vec<_> = self.quests[copy].bound.iter()
                .map(|(name, ty)| (name, self.types.name(*ty)))
                .filter(|(_, ty)| ty.chars().count() < 50)
                .map(|(name, ty)| format!("{name} is {ty}")).collect();
            let types = if types.is_empty() { "with this type".into() } else { types.join(" and ") };
            message += &format!(" ({types} here, because of line {asked}{place})");
        }
        self.errors.push(MythError { code: Code::Semantic, file: name, line, col, message });
        UNKNOWN
    }

    fn name(&self, ty: Type) -> String {
        self.types.name(ty)
    }

    fn name_of(&self, id: Id) -> Name {
        self.tree.name(id).unwrap().clone()
    }

    // Program

    pub fn check(&mut self) {
        let program = self.program.clone();
        self.find_places(&program);
        self.declare_types(&program);

        // In order, so a global can only use the ones written above it.
        for &var in &program.globals {
            self.file = self.tree[var].file;
            self.declare(var);
        }
        for &chest in &program.chests {
            self.file = self.tree[chest].file;
            for var in self.fields_of(chest) {
                if !self.is_holder(var) {
                    let ty = self.var_type(var);
                    self.check_init(var, ty);
                    self.hand_over_init(var);
                }
            }
        }
        for &quest in &program.quests {
            // With a <T>, this finds what is wrong whatever T is
            self.file = self.tree[quest].file;
            let info = self.info(quest);
            self.bound = self.quests[info].generics.iter().map(|name| (name.clone(), UNKNOWN)).collect();
            self.check_quest(quest);
        }
        (self.file, self.quest, self.bound) = (self.main(), None, vec![]);
        if let Some(body) = &program.body {
            self.check_block(body);
        }
        while let Some(copy) = self.waiting.pop_front() {
            self.copy = Some(copy);
            let info = self.quests[copy].clone();
            (self.file, self.bound) = (self.tree[info.node].file, info.bound);
            self.check_quest(info.node);
        }
        (self.copy, self.quest, self.bound) = (None, None, vec![]);

        let (mut kept, mut copies) = (vec![], vec![]);
        for &quest in &self.written {
            let info = &self.quests[self.info(quest)];
            if info.generics.is_empty() {
                kept.push(quest);
            }
            copies.extend(info.copies.iter().map(|(_, copy)| self.quests[*copy].node));
        }
        kept.append(&mut copies);
        self.program.quests = kept;
        self.check_pandoras();

        let order: HashMap<Name, File> = self.files.iter().enumerate().map(|(i, file)| (file.name.clone(), i)).collect();
        self.errors.sort_by_key(|e| (order[&e.file], e.line, e.col));
    }

    /// Find out what each name outside every block is.
    fn find_places(&mut self, program: &Program) {
        let mut everything: Vec<Id> = [&program.chests, &program.quests, &program.globals].into_iter().flatten().copied().collect();
        everything.sort_by_key(|&id| (self.tree[id].file, self.tree[id].line, self.tree[id].col));
        for id in everything {
            self.file = self.tree[id].file;
            let name = self.name_of(id);
            let places = self.places_of(&name);
            match places.iter().find(|(file, _)| *file == self.tree[id].file) {
                Some((_, Outside::Node(other))) => {
                    let line = self.tree[*other].line;
                    self.error(id, format!("{} is already declared on line {line}", quoted(&name)));
                }
                _ => self.add_place(&name, Outside::Node(id)),
            }
            self.check_new_name(id, "name");
        }
        for file in 0..self.files.len() {
            self.file = file;
            for summon in self.files[file].summons.clone() {
                let Some(alias) = &summon.alias else { continue };
                let first = self.alias(file, alias).unwrap();
                if first != summon.name {
                    self.error_at((summon.line, summon.col),
                        format!("{} already stands for {}", quoted(alias), path_of(&first)));
                }
            }
        }
        if let Some(basics) = self.files.iter().position(|file| &*file.name == BASICS) {
            self.file = basics;
            for (name, _, _) in NATIVE {
                self.add_place(&name.into(), Outside::BuiltIn);
            }
        }
    }

    fn places_of(&self, name: &str) -> Vec<(File, Outside)> {
        self.places.get(name).cloned().unwrap_or_default()
    }

    fn add_place(&mut self, name: &Name, place: Outside) {
        let places = self.places.entry(name.clone()).or_default();
        if places.is_empty() {
            self.names.push(name.clone());
        }
        match places.iter_mut().find(|(file, _)| *file == self.file) {
            Some(old) => old.1 = place,
            None => places.push((self.file, place)),
        }
    }

    /// Give each CHEST and QUEST its type.
    fn declare_types(&mut self, program: &Program) {
        let mut times: HashMap<Name, usize> = HashMap::new();
        for &chest in &program.chests {
            *times.entry(self.name_of(chest)).or_default() += 1;
        }
        for &chest in &program.chests {
            let name = self.name_of(chest);
            let shown = if times[&name] == 1 { name.to_string() } else { format!("{name} ({})", self.path(self.tree[chest].file)) };
            let ty = self.types.add_chest(chest, shown);
            if let Kind::Chest { info, .. } = &mut self.tree[chest].kind {
                *info = ty;
            }
        }
        for &quest in &program.quests {
            self.file = self.tree[quest].file;
            let generics = self.check_generics(quest);
            let source = (!generics.is_empty()).then(|| self.tree.copy(quest));
            self.bound = generics.iter().map(|name| (name.clone(), UNKNOWN)).collect();
            let info = self.new_quest(quest);
            (self.quests[info].generics, self.quests[info].source) = (generics, source);
            self.bound = vec![];
        }
        // Something that only a CHEST itself has inside of it isn't used yet
        let used_by_quests = self.used_chests.clone();
        for &chest in &program.chests {
            self.file = self.tree[chest].file;
            self.declare_fields(chest);
        }
        self.used_chests = used_by_quests;
        for i in 0..self.types.chests.len() {
            let own = self.tree_chest(self.types.chests[i].node);
            for field in 0..self.types.chests[i].fields.len() {
                let inner = self.types.innermost(self.types.chests[i].fields[field].ty);
                if inner != own {
                    self.used_chests.insert(inner);
                }
            }
        }
        self.check_endless_chests();
    }

    /// The QuestInfo of a QUEST that gets its type now
    fn new_quest(&mut self, quest: Id) -> QuestId {
        let Kind::Quest { params, reward, reward_dims, .. } = self.tree[quest].kind.clone() else { unreachable!() };
        let ty = self.quest_type(&params, reward, reward_dims);
        let Shape::Quest(params, reward) = self.types.shape(ty).clone() else { unreachable!() };
        self.quests.push(QuestInfo {
            node: quest, ty, params, reward, is_called: false, generics: vec![], source: None, copies: vec![],
            bound: vec![], origin: None, asked: (0, 0),
        });
        let new = self.quests.len() - 1;
        if let Kind::Quest { info, .. } = &mut self.tree[quest].kind {
            *info = Some(new);
        }
        new
    }

    pub fn info(&self, quest: Id) -> QuestId {
        match self.tree[quest].kind { Kind::Quest { info: Some(info), .. } => info, _ => unreachable!() }
    }

    pub fn tree_chest(&self, chest: Id) -> Type {
        match self.tree[chest].kind { Kind::Chest { info, .. } => info, _ => unreachable!() }
    }

    fn fields_of(&self, chest: Id) -> Vec<Id> {
        match &self.tree[chest].kind { Kind::Chest { fields, .. } => fields.clone(), _ => vec![] }
    }

    /// Does this variable hold a QUEST?
    fn is_holder(&self, var: Id) -> bool {
        matches!(&self.tree[var].kind, Kind::Var { type_name: Some(ty), .. } if matches!(self.tree[*ty].kind, Kind::QuestShape { .. }))
    }

    fn declare_fields(&mut self, chest: Id) {
        let ty = self.tree_chest(chest);
        for var in self.fields_of(chest) {
            self.check_new_name(var, "field");
            let field_type = if self.is_holder(var) { self.kept_quest(var, true) } else { self.var_type(var) };
            let name = self.name_of(var);
            if self.types.field(ty, &name).is_some() {
                let chest = self.name_of(chest);
                self.error(var, format!("{chest} already has a field named {}", quoted(&name)));
                continue;
            }
            let constant = self.is_constant(var);
            self.types.chest_mut(ty).fields.push(Field { name, var, ty: field_type, constant, offset: 0 });
        }
        self.types.place_fields(ty);
    }

    fn is_constant(&self, id: Id) -> bool {
        matches!(self.tree[id].kind, Kind::Var { constant: true, .. })
    }

    /// A CHEST that builds itself inside itself would never finish.
    fn check_endless_chests(&mut self) {
        // The fields of each CHEST that start with another one in them
        let needs: Vec<Vec<(Id, Type)>> = self.types.chests.iter().map(|chest| {
            chest.fields.iter().filter_map(|field| {
                let inner = self.types.innermost(field.ty);
                let Kind::Var { init, .. } = &self.tree[field.var].kind else { return None };
                let builds = init.map_or(true, |init| matches!(self.tree[init].kind, Kind::ArrayLit { .. }));
                (builds && self.types.chest(inner).is_some()).then_some((field.var, inner))
            }).collect()
        }).collect();
        let number = |ty: Type| match self.types.shape(ty) { Shape::Chest(i) => *i, _ => unreachable!() };
        let reaches = |start: Type, goal: usize| {
            let (mut seen, mut waiting) = (HashSet::new(), vec![number(start)]);
            while let Some(chest) = waiting.pop() {
                if chest == goal {
                    return true;
                }
                if seen.insert(chest) {
                    waiting.extend(needs[chest].iter().map(|(_, inner)| number(*inner)));
                }
            }
            false
        };
        let mut endless = vec![];
        for (chest, fields) in needs.iter().enumerate() {
            endless.extend(fields.iter().filter(|(_, inner)| reaches(*inner, chest)).map(|(var, _)| (chest, *var)));
        }
        if endless.is_empty() {
            // Building one goes as deep as they are in each other
            let mut depths = vec![0; needs.len()];
            for start in 0..needs.len() {
                let mut waiting = vec![start];
                while let Some(&chest) = waiting.last() {
                    let inner = || needs[chest].iter().map(|(_, inner)| number(*inner));
                    let first: Vec<usize> = inner().filter(|chest| depths[*chest] == 0).collect();
                    if first.is_empty() {
                        depths[chest] = 1 + inner().map(|chest| depths[chest]).max().unwrap_or(0);
                        waiting.pop();
                    }
                    waiting.extend(first);
                }
            }
            if let Some(deep) = depths.iter().position(|depth| *depth > MAX_CHESTS) {
                let chest = &self.types.chests[deep];
                let (node, name) = (chest.node, chest.name.clone());
                self.file = self.tree[node].file;
                self.error(node, format!("{name} has more than {MAX_CHESTS} CHESTs inside each other"));
            }
        }
        for (chest, var) in endless {
            let chest = &self.types.chests[chest];
            self.file = self.tree[chest.node].file;
            let Kind::Var { name, type_name: Some(ty), .. } = &self.tree[var].kind else { unreachable!() };
            let message = format!("{} would contain itself forever. Start it empty instead: {} {name} = NONE;",
                chest.name, self.name_of(*ty));
            self.error(var, message);
        }
    }

    // A PANDORA can't change, and not under another name either

    /// The variable or PANDORA field that a CHEST or an array came from
    fn owner(&self, mut id: Id) -> Option<Id> {
        loop {
            match &self.tree[id].kind {
                Kind::Field { base, name } => {
                    if let Some(field) = self.types.field(self.tree.ty(*base), name).filter(|field| field.constant) {
                        return Some(field.var);
                    }
                    id = *base;
                }
                Kind::Index { base, .. } => id = *base,
                Kind::Name { symbol, .. } => return symbol.map(|symbol| self.symbols[symbol].node),
                _ => return None,
            }
        }
    }

    /// Remember that ``target`` is now another way to reach ``value``.
    fn hand_over(&mut self, value: Id, target: Option<Id>) {
        if let Kind::ArrayLit { items } = &self.tree[value].kind {
            for item in items.clone() {
                self.hand_over(item, target);
            }
            return;
        }
        let ty = self.tree.ty(value);
        if self.types.item(ty).is_none() && self.types.chest(ty).is_none() {
            return;
        }
        let target = target.and_then(|target| match &self.tree[target].kind {
            Kind::Name { symbol, .. } => symbol.map(|symbol| self.symbols[symbol].node),
            Kind::Var { .. } | Kind::Param { .. } => Some(target),
            _ => None,
        });
        if let Some(owner) = self.owner(value) {
            self.handed.push(Handed { owner, target, value, file: self.file });
        }
    }

    fn hand_over_init(&mut self, var: Id) {
        if let Kind::Var { init: Some(init), .. } = self.tree[var].kind {
            self.hand_over(init, Some(var));
        }
    }

    fn check_pandoras(&mut self) {
        // A variable can hold any QUEST that fits, so look at all of those
        let mut kept = vec![];
        for &quest in &self.kept {
            if !kept.contains(&quest) {
                kept.push(quest);
            }
        }
        for (position, value, ty, file) in std::mem::take(&mut self.given) {
            self.file = file;
            for &quest in &kept {
                if self.quests[quest].ty == ty {
                    let param = self.params_of(self.quests[quest].node)[position];
                    self.hand_over(value, Some(param));
                }
            }
        }
        // A change through one name is a change for every name it came from.
        let handed = std::mem::take(&mut self.handed);
        let mut found = true;
        while found {
            found = false;
            for Handed { owner, target, value, .. } in &handed {
                if !self.changed.contains_key(owner) && target.map_or(true, |target| self.changed.contains_key(&target)) {
                    self.changed.insert(*owner, *value);
                    found = true;
                }
            }
        }
        for Handed { owner, target, value, file } in handed {
            self.file = file;
            if !self.is_constant(owner) || target.is_some_and(|target| self.is_constant(target)) {
                continue;
            }
            let name = quoted(&self.name_of(owner));
            match target {
                None => {
                    self.error(value, format!("{name} is a PANDORA, so it can't be stored or \
                        given back where something else could change it"));
                }
                Some(target) => if let Some(change) = self.changed.get(&target) {
                    let line = self.tree[*change].line;
                    let target = quoted(&self.name_of(target));
                    self.error(value, format!("{name} is a PANDORA and can't be changed, but \
                        {target} is changed on line {line}"));
                }
            }
        }
        self.file = self.main();
    }

    fn params_of(&self, quest: Id) -> Vec<Id> {
        match &self.tree[quest].kind { Kind::Quest { params, .. } => params.clone(), _ => vec![] }
    }

    // A QUEST with a <T>

    fn check_generics(&mut self, quest: Id) -> Vec<Name> {
        let Kind::Quest { name, params, generics, .. } = self.tree[quest].kind.clone() else { unreachable!() };
        let inside: HashSet<Name> = self.tree.walk(params)
            .filter_map(|id| match &self.tree[id].kind { Kind::TypeName { name } => Some(name.clone()), _ => None }).collect();
        let mut seen: Vec<Name> = vec![];
        for id in generics {
            let own = self.name_of(id);
            let is_taken = self.places_of(&own).iter()
                .any(|(file, _)| *file == self.file || self.opened[self.file].contains(&self.files[*file].name));
            if is_taken || seen.contains(&own) {
                self.error(id, format!("{} already means something else here. Use a new name, like T", quoted(&own)));
            } else if !inside.contains(&own) {
                self.error(id, format!("What {own} is comes from the values you give, so a parameter \
                    needs it too, like {name}<{own}>({own} x)"));
            }
            seen.push(own);
        }
        seen
    }

    /// The copy of a QUEST with a <T> that fits these values
    fn copy_for(&mut self, id: Id, quest: QuestId, args: &[Id]) -> Option<QuestId> {
        let QuestInfo { node, generics, source, .. } = self.quests[quest].clone();
        let types: Vec<Type> = args.iter().map(|&arg| self.tree.ty(arg)).collect();
        let params = self.params_of(node);
        let mut bound: HashMap<Name, Type> = HashMap::new();
        for (&param, &found) in params.iter().zip(&types) {
            self.bind_param(param, found, &generics, &mut bound);
        }
        if types.contains(&UNKNOWN) || bound.values().any(|ty| *ty == UNKNOWN) {
            return None;
        }
        for ((&param, &arg), &found) in params.iter().zip(args).zip(&types) {
            let Kind::Param { type_name, name, dims, .. } = self.tree[param].kind.clone() else { unreachable!() };
            let missing = self.tree.walk([type_name])
                .filter_map(|part| match &self.tree[part].kind { Kind::TypeName { name } => Some(name.clone()), _ => None })
                .find(|name| generics.contains(name) && !bound.contains_key(name));
            let Some(missing) = missing else { continue };
            if found == NOTHING {
                let name = self.name_of(arg);
                self.error(arg, format!("{name} has no REWARD, so it has no value to use"));
            } else if found == NONE {
                self.error(arg, format!("NONE can be any CHEST, so it does not say what {missing} is"));
            } else {
                let is_quest = matches!(self.tree[type_name].kind, Kind::QuestShape { .. });
                let shape = if is_quest { "a QUEST".into() } else { format!("{missing}{}", "[]".repeat(dims)) };
                let message = format!("{} of {} needs {shape} but got {}", quoted(&name), self.name_of(id), self.name(found));
                self.error(arg, message);
            }
            return None;
        }
        // Without one that no parameter has, see check_generics
        let types: Vec<Type> = generics.iter().map(|name| bound.get(name).copied()).collect::<Option<_>>()?;
        if let Some((_, copy)) = self.quests[quest].copies.iter().find(|(known, _)| *known == types) {
            return Some(*copy);
        }
        if self.quests[quest].copies.len() == MAX_COPIES {
            let name = self.name_of(id);
            self.error(id, format!("{name} would need a copy for more than {MAX_COPIES} types. \
                Does it call itself with another type every time?"));
            return None;
        }
        let copy = self.tree.copy(source.unwrap());
        if let Kind::Quest { generics, .. } = &mut self.tree[copy].kind {
            generics.clear();
        }
        let bound: Vec<_> = generics.into_iter().zip(types.clone()).collect();
        let around = (self.file, std::mem::replace(&mut self.bound, bound.clone()));
        self.file = self.tree[copy].file;
        let info = self.new_quest(copy);
        let asked = (around.0, self.tree[id].line);
        self.quests[info] = QuestInfo { bound, origin: Some(quest), asked, ..self.quests[info].clone() };
        self.quests[quest].copies.push((types, info));
        (self.file, self.bound) = around;
        self.waiting.push_back(info);
        Some(info)
    }

    fn bind_param(&self, param: Id, found: Type, names: &[Name], bound: &mut HashMap<Name, Type>) {
        if let Kind::Param { type_name, dims, .. } = self.tree[param].kind {
            self.bind(type_name, dims, found, names, bound);
        }
    }

    /// Work out what each T is, by putting a parameter next to its value.
    fn bind(&self, type_name: Id, dims: usize, mut found: Type, names: &[Name], bound: &mut HashMap<Name, Type>) {
        for _ in 0..dims {
            if found != UNKNOWN {
                match self.types.item(found) { Some(item) => found = item, None => return }
            }
        }
        match (&self.tree[type_name].kind, self.types.shape(found)) {
            (Kind::QuestShape { params, reward, reward_dims }, Shape::Quest(takes, gives)) => {
                let params = params.as_deref().unwrap_or_default();
                if params.len() == takes.len() {
                    for (&param, &its) in params.iter().zip(takes) {
                        self.bind_param(param, its, names, bound);
                    }
                    if let Some(reward) = reward {
                        self.bind(*reward, *reward_dims, *gives, names, bound);
                    }
                }
            }
            (Kind::TypeName { name }, _) if names.contains(name) && found != NONE && found != NOTHING => {
                bound.entry(name.clone()).or_insert(found);
            }
            _ => {}
        }
    }

    /// What to tell about the copies
    pub fn made(&self) -> String {
        let copies: usize = self.written.iter().map(|quest| self.quests[self.info(*quest)].copies.len()).sum();
        match copies {
            0 => String::new(),
            1 => ", 1 copy made for a <T>".into(),
            _ => format!(", {copies} copies made for a <T>"),
        }
    }

    /// BLESSED or CURSED, when the type that T has in this copy decides it:
    /// ORACLE(x) == "GOLD"
    fn settled(&self, test: Id) -> Option<bool> {
        self.copy?;
        match self.tree[test].kind {
            Kind::Unary { op: Op::Not, operand } => self.settled(operand).map(|known| !known),
            Kind::Binary { op: op @ (Op::And | Op::Or), left, right } => {
                let (left, right) = (self.settled(left), self.settled(right));
                let decides = op == Op::Or;
                if left == Some(decides) || right == Some(decides) {
                    return Some(decides);
                }
                (left.is_some() && right.is_some()).then_some(!decides)
            }
            Kind::Binary { op: op @ (Op::Eq | Op::Ne), left, right } => {
                Some((self.type_shown(left)? == self.type_shown(right)?) == (op == Op::Eq))
            }
            _ => None,
        }
    }

    /// The type that ORACLE(x) gives, or the text itself: "GOLD"
    fn type_shown(&self, id: Id) -> Option<String> {
        match &self.tree[id].kind {
            Kind::Text(text) => Some(text.to_string()),
            Kind::Call { name, args, .. } if &**name == "ORACLE" && matches!(self.tree[args[0]].kind, Kind::Name { .. }) => {
                Some(self.name(self.tree.ty(args[0])))
            }
            _ => None,
        }
    }

    fn check_quest(&mut self, quest: Id) {
        let info = self.info(quest);
        self.quest = Some(info);
        let Kind::Quest { params, body, .. } = self.tree[quest].kind.clone() else { unreachable!() };
        self.scopes.push(HashMap::new());
        for (&param, ty) in params.iter().zip(self.quests[info].params.clone()) {
            let new = self.add_symbol(param, ty, false);
            if let Kind::Param { symbol, .. } = &mut self.tree[param].kind {
                *symbol = Some(new);
            }
            if body.is_none() {
                self.symbols[new].reads += 1; // by the computer
            }
        }
        let name = self.name_of(quest);
        let Some(body) = body else {
            self.scopes.pop();
            if !self.files[self.tree[quest].file].is_library {
                self.error(quest, format!("Say what {name} does in a block after it: |<| ... |>|"));
            }
            return;
        };
        self.check_statements(&body);
        self.scopes.pop();
        let reward = self.quests[info].reward;
        if reward != NOTHING && !self.tree.always_bestows(&self.body_of(quest)) {
            let of = if reward == UNKNOWN { String::new() } else { format!(" of {}", self.name(reward)) };
            self.error(quest, format!("{name} promises a REWARD{of}, but can reach its end without a BESTOW"));
        }
    }

    fn body_of(&self, quest: Id) -> Block {
        match &self.tree[quest].kind { Kind::Quest { body: Some(body), .. } => body.clone(), _ => vec![] }
    }

    // Names and types

    /// What a name that is outside every block means in this file: the one in
    /// the file itself, or else the one in a file that it SUMMONs. An error
    /// was given already for Err.
    fn outside(&mut self, id: Id, name: &Name) -> Result<Option<Outside>, ()> {
        if let Some((alias, name)) = name.rsplit_once('.') {
            return self.outside_as(id, alias, name).map(Some);
        }
        let places = self.places_of(name);
        if let Some((_, own)) = places.iter().find(|(file, _)| *file == self.file) {
            return Ok(Some(*own));
        }
        let near: Vec<File> = places.iter().map(|(file, _)| *file)
            .filter(|file| self.opened[self.file].contains(&self.files[*file].name)).collect();
        if near.len() > 1 {
            let first = self.files[near[0]].name.clone();
            let short = first.chars().take(1).collect::<String>().to_lowercase();
            let message = format!("{} is in {} and in {}, so it could mean both. Give one of the files a \
                short name, like SUMMON \"{first}\" AS {short}; and write {short}.{name}",
                quoted(name), self.path(near[0]), self.path(near[1]));
            self.error(id, message);
            return Err(());
        }
        let Some(file) = near.first().copied().or(places.first().map(|(file, _)| *file)) else {
            return Ok(None);
        };
        self.reach(id, name, file);
        Ok(places.iter().find(|(other, _)| *other == file).map(|(_, place)| *place))
    }

    fn alias(&self, file: File, alias: &str) -> Option<Name> {
        self.aliases[file].iter().find(|(name, _)| &**name == alias).map(|(_, file)| file.clone())
    }

    /// The short name of a file here
    fn alias_of(&self, file: &str) -> Option<Name> {
        self.aliases[self.file].iter().find(|(_, name)| &**name == file).map(|(alias, _)| alias.clone())
    }

    fn file_named(&self, name: &str) -> Option<File> {
        self.files.iter().position(|file| &*file.name == name)
    }

    /// What a.hit means after SUMMON "arena" AS a;
    fn outside_as(&mut self, id: Id, alias: &str, name: &str) -> Result<Outside, ()> {
        let Some(file) = self.alias(self.file, alias) else {
            // The whole name of something in the library, see with_aliases
            let whole = self.name_of(id);
            let message = match self.alias_of(alias) {
                Some(short) => format!("{} is called {short} here, so write {short}.{name}", path_of(alias)),
                None => format!("Write SUMMON \"{alias}\"; at the top to use {whole}"),
            };
            self.error(id, message);
            return Err(());
        };
        let file = self.file_named(&file).unwrap();
        self.used_files.insert((self.file, file));
        if let Some((_, found)) = self.places_of(name).iter().find(|(other, _)| *other == file) {
            return Ok(*found);
        }
        let options = self.names.iter().filter(|name| self.places[*name].iter().any(|(other, _)| *other == file));
        let tip = suggest(name, options.map(|name| name.to_string()));
        self.error(id, format!("There is no {} in {}{tip}", quoted(name), self.path(file)));
        Err(())
    }

    /// The names outside every block of one kind of node
    fn outside_names(&self, fits: fn(&Kind) -> bool) -> Vec<String> {
        self.names.iter().filter(|name| self.places[*name].iter().any(|(_, place)| match place {
            Outside::Node(id) => fits(&self.tree[*id].kind),
            Outside::BuiltIn => false,
        })).map(|name| name.to_string()).collect()
    }

    fn type_from(&mut self, type_name: Id) -> Type {
        if let Kind::QuestShape { params, reward, reward_dims } = self.tree[type_name].kind.clone() {
            let ty = self.quest_type(params.as_deref().unwrap_or_default(), reward, reward_dims);
            let is_wrong = matches!(self.types.shape(ty), Shape::Quest(params, reward) if params.contains(&UNKNOWN) || *reward == UNKNOWN);
            return if is_wrong { UNKNOWN } else { ty };
        }
        let name = self.name_of(type_name);
        if let Some(simple) = primitive(&name) {
            return simple;
        }
        if let Some((_, bound)) = self.bound.iter().find(|(own, _)| *own == name) {
            return *bound;
        }
        if let Some(known) = self.type_names.get(&type_name) {
            return *known;
        }
        let found = match self.outside(type_name, &name) {
            Ok(Some(Outside::Node(chest))) if matches!(self.tree[chest].kind, Kind::Chest { .. }) => {
                let ty = self.tree_chest(chest);
                self.used_chests.insert(ty);
                ty
            }
            Ok(_) => self.unknown("CHEST", type_name, self.outside_names(|kind| matches!(kind, Kind::Chest { .. }))),
            Err(()) => UNKNOWN,
        };
        self.type_names.insert(type_name, found);
        found
    }

    /// The type of a QUEST, or of a parameter that takes one
    fn quest_type(&mut self, params: &[Id], reward: Option<Id>, reward_dims: usize) -> Type {
        let params = params.iter().map(|&param| {
            let Kind::Param { type_name, dims, .. } = self.tree[param].kind else { unreachable!() };
            let item = self.type_from(type_name);
            self.types.array_of(item, dims)
        }).collect();
        let reward = self.reward_type(reward, reward_dims);
        self.types.quest(params, reward)
    }

    fn reward_type(&mut self, reward: Option<Id>, dims: usize) -> Type {
        let Some(reward) = reward else { return NOTHING };
        let item = self.type_from(reward);
        self.types.array_of(item, dims)
    }

    fn var_type(&mut self, var: Id) -> Type {
        let Kind::Var { type_name: Some(type_name), dims, .. } = &self.tree[var].kind else { unreachable!() };
        let (type_name, depth) = (*type_name, dims.len());
        let item = self.type_from(type_name);
        self.types.array_of(item, depth)
    }

    /// Only what a file SUMMONs itself can be used in it.
    fn reach(&mut self, id: Id, name: &str, file: File) {
        if file == self.file {
            return;
        }
        self.used_files.insert((self.file, file));
        let (shown, path, wanted) = (quoted(name), self.path(file), self.files[file].name.clone());
        let summons = |from: File| self.files[from].summons.iter().map(|summon| &summon.name);
        if self.needs(file, self.file) {
            self.error(id, format!("{shown} is in {path}, which needs this file itself. Move it here, or to a third file"));
        } else if !summons(self.file).any(|name| *name == wanted) {
            self.error(id, format!("{shown} is in {path}. {}", how_to_use(name, &wanted)));
        } else if !self.opened[self.file].contains(&wanted) {
            // Without one, two files got the same name, which is an error already
            if let Some(alias) = self.alias_of(&wanted) {
                self.error(id, format!("{shown} is in {path}, so write {alias}.{name}"));
            }
        }
    }

    /// Does a file SUMMON another one, maybe through a third one?
    fn needs(&self, file: File, other: File) -> bool {
        let (mut seen, mut waiting) = (HashSet::new(), vec![file]);
        while let Some(file) = waiting.pop() {
            for summon in &self.files[file].summons {
                let Some(next) = self.file_named(&summon.name) else { continue };
                if next == other {
                    return true;
                }
                if seen.insert(next) {
                    waiting.push(next);
                }
            }
        }
        false
    }

    /// There is no CHEST or QUEST with this name. Is it in another file?
    fn unknown(&mut self, kind: &str, id: Id, options: Vec<String>) -> Type {
        let name = self.name_of(id);
        for (file, source) in self.project {
            if self.file_named(file).is_none() && declares(source, kind, &name) {
                return self.error(id, format!("{} is in {}. {}", quoted(&name), path_of(file), how_to_use(&name, file)));
            }
        }
        let tip = suggest(&name, options);
        self.error(id, format!("There is no {kind} named {}{tip}", quoted(&name)))
    }

    fn check_new_name(&mut self, id: Id, kind: &str) {
        let name = self.name_of(id);
        if name.contains('.') {
            self.error(id, format!("A new {kind} can't have a dot in it"));
        } else if kind == "field" {
        } else if let Some(file) = self.alias(self.file, &name) {
            self.error(id, format!("{} already stands for {}", quoted(&name), path_of(&file)));
        } else if self.aliases[self.file].iter().any(|(alias, _)| alias.strip_prefix(&*name).is_some_and(|rest| rest.starts_with('.'))) {
            self.error(id, format!("{} already stands for a folder that you SUMMON from", quoted(&name)));
        }
    }

    fn add_symbol(&mut self, id: Id, ty: Type, constant: bool) -> Sym {
        let name = self.name_of(id);
        let symbol = Symbol {
            name: name.clone(), node: id, ty, constant, is_global: self.scopes.is_empty(), file: self.file,
            is_counted: false, hides: None, reads: 0, writes: 0, is_loop: false,
        };
        self.symbols.push(symbol);
        let new = self.symbols.len() - 1;
        if self.copy.is_none() {
            self.seen.push(new);
        }
        if self.scopes.is_empty() {
            return new;
        }
        self.check_new_name(id, "name");
        let last = self.scopes.len() - 1;
        if self.scopes[last].contains_key(&name) {
            self.error(id, format!("{} is already declared in this block", quoted(&name)));
        }
        let around = self.scopes[..last].iter().rev().find_map(|scope| scope.get(&name).copied());
        self.symbols[new].hides = around.or_else(|| self.hidden_outside(&name));
        self.scopes[last].insert(name, new);
        new
    }

    /// The variable outside every block with this name, for the linter
    fn hidden_outside(&self, name: &str) -> Option<Sym> {
        let places = self.places.get(name)?;
        let opened = self.opened[self.file].iter().filter_map(|name| self.file_named(name));
        [self.file].into_iter().chain(opened).find_map(|file| {
            let (_, place) = places.iter().find(|(other, _)| *other == file)?;
            match place { Outside::Node(id) => self.symbol_of(*id), Outside::BuiltIn => None }
        })
    }

    fn symbol_of(&self, id: Id) -> Option<Sym> {
        match self.tree[id].kind { Kind::Var { symbol, .. } | Kind::Name { symbol, .. } => symbol, _ => None }
    }

    fn in_scopes(&self, name: &str) -> Option<Sym> {
        self.scopes.iter().rev().find_map(|scope| scope.get(name).copied())
    }

    fn find(&mut self, id: Id) -> Found {
        let name = self.name_of(id);
        if let Some(symbol) = self.in_scopes(&name) {
            return Found::Symbol(symbol);
        }
        let Ok(found) = self.outside(id, &name) else { return Found::Wrong };
        let mut is_quest = found == Some(Outside::BuiltIn);
        if let Some(Outside::Node(node)) = found {
            if let Some(symbol) = self.symbol_of(node) {
                return Found::Symbol(symbol);
            }
            is_quest = matches!(self.tree[node].kind, Kind::Quest { .. });
            if is_quest && self.quest_fits == Some(id) {
                let info = self.info(node);
                if self.quests[info].generics.is_empty() {
                    return Found::Quest(info);
                }
                self.error(id, format!("{name} works with any type, so it can only be called. \
                    Put that call in a QUEST of your own and use that one"));
                return Found::Wrong;
            }
        } else if is_quest && self.quest_fits == Some(id) {
            self.error(id, format!("{name} is built into Mythos, so it can only be \
                called. Put that call in a QUEST of your own and use that one"));
            return Found::Wrong;
        }
        let shown = quoted(&name);
        let message = if is_quest || found.is_none() && library::plain_quests().any(|quest| quest == &*name) {
            format!("{shown} is a QUEST. Call it with {name}(...)")
        } else if let Some(file) = self.alias(self.file, &name) {
            format!("{shown} stands for the file {}. Say what you want from it, like {name}.name", path_of(&file))
        } else if let Some(file) = first_in_folder(&name, self.project) {
            format!("{shown} is a folder. Say which file in it, like {file}")
        } else {
            let mut names = self.outside_names(|kind| matches!(kind, Kind::Var { .. }));
            for scope in &self.scopes {
                let mut inside: Vec<_> = scope.keys().map(|name| name.to_string()).collect();
                inside.sort();
                names.append(&mut inside);
            }
            names.retain(|other| *other != *name);
            format!("{shown} is not declared{}", suggest(&name, names))
        };
        self.error(id, message);
        Found::Wrong
    }

    // Declarations

    fn declare(&mut self, var: Id) {
        let name = self.name_of(var);
        let ty = if self.is_holder(var) {
            self.kept_quest(var, false)
        } else {
            let ty = self.var_type(var);
            let Kind::Var { type_name: Some(type_name), init, dims, .. } = &self.tree[var].kind else { unreachable!() };
            let is_empty = init.is_none() || dims.iter().any(Option::is_some);
            let type_name = self.name_of(*type_name);
            let inner = self.bound.iter().find(|(name, _)| *name == type_name).map(|(_, ty)| *ty);
            self.check_init(var, ty);
            if is_empty && inner.is_some_and(|ty| self.types.item(ty).is_some() || self.types.is_quest(ty)) {
                self.error(var, format!("{name} needs its values right away"));
            }
            ty
        };
        let Kind::Var { constant, init, .. } = self.tree[var].kind else { unreachable!() };
        if constant && init.is_none() {
            self.error(var, format!("PANDORA {name} needs a value, because it can never change"));
        }
        // Added last, so that GOLD a = a; doesn't see itself.
        let new = self.add_symbol(var, ty, constant);
        if let Kind::Var { symbol, .. } = &mut self.tree[var].kind {
            *symbol = Some(new);
        }
        self.hand_over_init(var);
    }

    /// QUEST<GOLD> yow = x; always has a value, and takes the same as x.
    fn kept_quest(&mut self, var: Id, is_field: bool) -> Type {
        let Kind::Var { name, dims, init, type_name: Some(shape), constant, .. } = self.tree[var].kind.clone() else { unreachable!() };
        let Kind::QuestShape { reward, reward_dims, .. } = self.tree[shape].kind else { unreachable!() };
        let reward = self.reward_type(reward, reward_dims);
        let shown = self.types.holder(reward);
        if !dims.is_empty() {
            return self.error(var, "An array can't hold a QUEST. A variable or a CHEST can");
        }
        let Some(init) = init else {
            return if constant { UNKNOWN } else {
                self.error(var, format!("Say which QUEST this is, like {shown} {name} = other;"))
            };
        };
        if is_field && !matches!(self.tree[init].kind, Kind::Name { .. }) {
            return self.error(init, format!("In a CHEST this has to be the name of a QUEST, like {shown} {name} = other;"));
        }
        let found = self.quest_or(init);
        if let Shape::Quest(_, gives) = self.types.shape(found) {
            let holder = self.types.holder(*gives);
            if holder != shown {
                self.error(var, format!("This gets a {}, so write {holder} {name}", self.name(found)));
            }
            return found;
        }
        if found == UNKNOWN {
            return found;
        }
        let message = format!("{name} needs a QUEST but got {}{}", self.name(found), self.quest_tip(init));
        self.error(init, message)
    }

    fn check_init(&mut self, var: Id, ty: Type) {
        let Kind::Var { name, mut dims, init, type_name: Some(type_name), .. } = self.tree[var].kind.clone() else { unreachable!() };
        for size in dims.iter_mut().flatten() {
            *size = self.convert_new(*size, GOLD, "An array size");
        }
        let mut value = init;
        if let Some(init) = init {
            if let Kind::ArrayLit { items } = &self.tree[init].kind {
                let count = items.len();
                self.check_literal(init, ty, &dims);
                if dims[0].is_none() {
                    let place = self.tree.place(var);
                    let size = self.tree.add(place, self.file, Kind::Num(count.to_string().into()));
                    self.tree[size].ty = GOLD;
                    dims[0] = Some(size);
                }
            } else {
                let found = self.expr(init);
                if self.is_other_depth(found, ty) {
                    let (found, type_name) = (self.name(found), self.name_of(type_name));
                    self.set_var(var, dims, value);
                    self.error(var, format!("This gets a {found} array, so write {type_name} {name}{}", brackets(&found)));
                    return;
                }
                value = Some(self.convert(init, ty, &name));
            }
        }
        self.set_var(var, dims, value);
    }

    /// Is this an array of the same things, but with more or fewer [ ]?
    fn is_other_depth(&self, found: Type, wanted: Type) -> bool {
        self.types.item(found).is_some() && found != wanted && self.types.innermost(found) == self.types.innermost(wanted)
    }

    fn set_var(&mut self, var: Id, new_dims: Vec<Option<Id>>, new_init: Option<Id>) {
        if let Kind::Var { dims, init, .. } = &mut self.tree[var].kind {
            (*dims, *init) = (new_dims, new_init);
        }
    }

    fn check_literal(&mut self, literal: Id, ty: Type, dims: &[Option<Id>]) {
        let Kind::ArrayLit { mut items } = self.tree[literal].kind.clone() else { unreachable!() };
        let item_type = if ty == UNKNOWN { Some(UNKNOWN) } else { self.types.item(ty) };
        let (Some(item_type), Some((size, inner))) = (item_type, dims.split_first()) else {
            self.error(literal, "This array is nested deeper than its declaration");
            return;
        };
        let size = size.and_then(|size| match &self.tree[size].kind { Kind::Num(text) => text.parse::<u64>().ok(), _ => None });
        if let Some(size) = size.filter(|size| items.len() as u64 > *size) {
            self.error(literal, format!("{} values do not fit in an array of {size}", items.len()));
        }
        for item in &mut items {
            if matches!(self.tree[*item].kind, Kind::ArrayLit { .. }) {
                self.check_literal(*item, item_type, inner);
            } else {
                *item = self.convert_new(*item, item_type, "This array");
            }
        }
        self.tree[literal].kind = Kind::ArrayLit { items };
    }

    // Statements

    fn check_block(&mut self, statements: &[Id]) {
        self.scopes.push(HashMap::new());
        self.check_statements(statements);
        self.scopes.pop();
    }

    fn check_statements(&mut self, statements: &[Id]) {
        for &id in statements {
            self.statement(id);
        }
    }

    fn statement(&mut self, id: Id) {
        // The parts are changed in a copy of the node, which then takes its place
        let mut kind = self.tree[id].kind.clone();
        match &mut kind {
            Kind::Declare { vars } => vars.iter().for_each(|&var| self.declare(var)),
            Kind::ExprStatement { value } => {
                self.expr(*value);
            }
            Kind::Assign { target, op, value } => self.assign(id, *target, *op, value),
            Kind::Offer { target } => {
                let ty = self.check_place(*target, "OFFER into");
                if ty != UNKNOWN && !ty.is_primitive() {
                    let name = self.name(ty);
                    self.error(*target, format!("OFFER can't read a whole {name}. Read its parts one by one"));
                }
            }
            Kind::Echo { value: Some(value) } => {
                let ty = self.expr(*value);
                if ty.is_primitive() {
                    *value = self.to_song(*value);
                } else if self.types.item(ty).is_some() || self.types.chest(ty).is_some() {
                    self.error(*value, format!("ECHO can't show {}. Show its parts one by one", self.article(ty)));
                } else if ty != UNKNOWN {
                    self.error(*value, format!("ECHO can't show {}", self.name(ty)));
                }
            }
            Kind::Trial { branches, verdict } => self.trial(branches, verdict),
            Kind::Hydra { subject, heads, slain } => self.hydra(*subject, heads, slain),
            Kind::Chrono { target, past, future, day, body } => self.chrono(*target, past, future, day, body),
            Kind::Hermes { target, source, body } => self.hermes(*target, *source, body),
            Kind::Prophecy { condition, body } => {
                self.condition(*condition, "PROPHECY");
                self.loop_body(body);
            }
            Kind::Jump(jump) => {
                let (block, name) = match jump {
                    Jump::Chop => (Inside::Hydra, "a HYDRA"),
                    _ => (Inside::Loop, "a CHRONO, HERMES or PROPHECY"),
                };
                if !self.inside.contains(&block) {
                    self.error(id, format!("{} can only be used inside {name}", jump.word()));
                }
            }
            Kind::Bestow { value } => self.bestow(id, value),
            _ => {}
        }
        self.tree[id].kind = kind;
    }

    /// Type of something that is about to be written to
    fn check_place(&mut self, id: Id, action: &str) -> Type {
        let ty = self.expr(id);
        if matches!(self.tree[id].kind, Kind::Call { .. }) {
            return self.error(id, format!("Can't {action} the result of a QUEST"));
        }
        if ty == UNKNOWN {
            return ty;
        }
        if matches!(self.tree[id].kind, Kind::Index { base, .. } if self.tree.ty(base) == SONG) {
            return self.error(id, "The characters of a SONG can't be changed. Build a new SONG instead");
        }
        let mut root = id;
        loop {
            let (base, is_constant) = match &self.tree[root].kind {
                Kind::Index { base, .. } => (*base, false),
                Kind::Field { base, name } => (*base, self.types.field(self.tree.ty(*base), name).is_some_and(|f| f.constant)),
                Kind::Name { symbol: Some(symbol), .. } => (root, self.symbols[*symbol].constant),
                _ => (root, false),
            };
            if is_constant {
                let name = quoted(&self.name_of(root));
                return self.error(id, format!("{name} is a PANDORA and can't be changed"));
            }
            if base == root {
                break;
            }
            root = base;
        }
        if let Kind::Name { name, symbol: Some(symbol), .. } = &self.tree[id].kind {
            if self.symbols[*symbol].is_counted {
                let name = quoted(name);
                return self.error(id, format!("{name} is counted by its CHRONO, so it can't be \
                    changed here. Use a PROPHECY to count in another way"));
            }
        }
        if let Kind::Field { base, .. } | Kind::Index { base, .. } = self.tree[id].kind {
            if let Some(owner) = self.owner(base) {
                self.changed.entry(owner).or_insert(id);
            }
        }
        ty
    }

    fn assign(&mut self, id: Id, target: Id, op: Option<Op>, value: &mut Id) {
        let ty = self.check_place(target, "assign to");
        if let Some(symbol) = self.symbol_of(target) {
            self.symbols[symbol].reads -= 1;
            self.symbols[symbol].writes += 1;
        }
        let Some(op) = op else {
            let what = self.describe(target);
            *value = self.convert_new(*value, ty, &what);
            self.hand_over(*value, Some(target));
            return;
        };
        let found = self.expr(*value);
        if ty == UNKNOWN || found == UNKNOWN {
            return;
        }
        let result = self.binary_type(id, op, ty, found);
        if result == SONG && ty == SONG {
            *value = self.to_song(*value);
        } else if result != UNKNOWN {
            let what = self.describe(target);
            *value = self.convert(*value, ty, &what);
        }
    }

    fn trial(&mut self, branches: &mut Vec<(Id, Block)>, verdict: &mut Option<Block>) {
        let mut kept = vec![];
        for (test, body) in std::mem::take(branches) {
            self.condition(test, "TRIAL");
            match self.settled(test) {
                Some(true) => {
                    *verdict = Some(body);
                    break;
                }
                None => kept.push((test, body)),
                // It is for another type, so it doesn't have to fit this one
                Some(false) => {}
            }
        }
        for (_, body) in &kept {
            self.check_block(body);
        }
        self.check_block(verdict.as_deref().unwrap_or_default());
        *branches = kept;
    }

    fn head(&self, head: Id) -> (Id, Block) {
        match &self.tree[head].kind { Kind::Head { value, body } => (*value, body.clone()), _ => unreachable!() }
    }

    fn hydra(&mut self, subject: Id, heads: &mut Vec<Id>, slain: &mut Option<Block>) {
        let mut ty = self.expr(subject);
        if ty != UNKNOWN && !ty.is_primitive() {
            ty = self.error(subject, format!("HYDRA can't compare {}", self.article(ty)));
        }
        let text_of = |head: Id| match &self.tree[self.head(head).0].kind { Kind::Text(text) => Some(text.to_string()), _ => None };
        let texts: Option<Vec<String>> = heads.iter().map(|head| text_of(*head)).collect();
        if let (Some(_), Some(shown), Some(texts)) = (self.copy, self.type_shown(subject).filter(|shown| !shown.is_empty()), texts) {
            // The type decides which HEAD it is, so the others don't have to fit
            if let Some(first) = texts.iter().position(|text| *text == shown) {
                if let Some(shared) = heads[first..].iter().map(|head| self.head(*head).1).find(|body| !body.is_empty()) {
                    *slain = Some(shared);
                }
            }
            heads.clear();
        }
        self.inside.push(Inside::Hydra);
        for (i, &head) in heads.iter().enumerate() {
            let (value, body) = self.head(head);
            let value = self.convert_new(value, ty, "This HEAD");
            self.tree[head].kind = Kind::Head { value, body: body.clone() };
            self.check_block(&body);
            // Without statements, a HEAD shares the ones of the next block
            let is_last = i == heads.len() - 1 && slain.is_none();
            if (!body.is_empty() || is_last) && !self.tree.leaves(&body) {
                self.error(head, "This HEAD needs CHOP; at its end");
            }
        }
        self.check_block(slain.as_deref().unwrap_or_default());
        self.inside.pop();
    }

    fn loop_target(&mut self, target: Id) -> Type {
        let Kind::Var { type_name: Some(type_name), .. } = self.tree[target].kind else {
            return self.check_place(target, "loop with");
        };
        let ty = self.type_from(type_name);
        let new = self.add_symbol(target, ty, false);
        self.symbols[new].is_loop = true;
        if let Kind::Var { symbol, .. } = &mut self.tree[target].kind {
            *symbol = Some(new);
        }
        ty
    }

    fn loop_body(&mut self, body: &[Id]) {
        self.inside.push(Inside::Loop);
        self.check_block(body);
        self.inside.pop();
    }

    fn chrono(&mut self, target: Id, past: &mut Id, future: &mut Id, day: &mut Option<Id>, body: &[Id]) {
        // The bounds can't use the new name, so check them before adding it.
        self.expr(*past);
        self.expr(*future);
        day.map(|day| self.expr(day));
        self.scopes.push(HashMap::new());
        let mut ty = self.loop_target(target);
        if let Kind::Var { symbol: Some(symbol), .. } = self.tree[target].kind {
            self.symbols[symbol].is_counted = true;
        }
        if ty != UNKNOWN && !ty.is_number() {
            let name = self.name(ty);
            ty = self.error(target, format!("CHRONO counts with GOLD or SILVER, not {name}"));
        }
        *past = self.convert(*past, ty, "PAST");
        *future = self.convert(*future, ty, "FUTURE");
        if let Some(day) = day {
            *day = self.convert(*day, ty, "DAY");
            if self.tree.constant_number(*day) == Some(0.0) {
                self.error(*day, "DAY 0 would never move, so the CHRONO would never end");
            }
        }
        self.loop_body(body);
        self.scopes.pop();
    }

    fn hermes(&mut self, target: Id, source: Id, body: &[Id]) {
        let found = self.expr(source);
        let item = if found == SONG { SONG } else { self.types.item(found).unwrap_or(UNKNOWN) };
        if found != UNKNOWN && found != SONG && self.types.item(found).is_none() {
            self.error(source, format!("HERMES needs an array or a SONG, not {}", self.article(found)));
        }
        self.scopes.push(HashMap::new());
        let ty = self.loop_target(target);
        if ty != UNKNOWN && item != UNKNOWN && ty != item && (item, ty) != (GOLD, SILVER) {
            let (item, ty) = (self.name(item), self.name(ty));
            self.error(target, format!("HERMES gives {item} values here, which do not fit in {ty}"));
        }
        self.hand_over(source, Some(target));
        self.loop_body(body);
        self.scopes.pop();
    }

    fn bestow(&mut self, id: Id, value: &mut Option<Id>) {
        let Some(quest) = self.quest else {
            self.error(id, "BESTOW can only be used inside a QUEST");
            return;
        };
        let (node, reward) = (self.quests[quest].node, self.quests[quest].reward);
        let name = self.name_of(node);
        if reward == NOTHING {
            // BESTOW NONE; is the older way to write BESTOW;
            if let Some(value) = value.take().filter(|value| !matches!(self.tree[*value].kind, Kind::Nothing)) {
                self.expr(value);
                self.error(id, format!("{name} has no REWARD, so it can only BESTOW;"));
            }
            return;
        }
        let Some(value) = value else {
            let reward = self.name(reward);
            self.error(id, format!("{name} must BESTOW a value of type {reward}"));
            return;
        };
        let found = if self.types.is_quest(reward) { self.quest_or(*value) } else { self.expr(*value) };
        if self.is_other_depth(found, reward) {
            let Kind::Quest { reward: Some(reward), .. } = self.tree[node].kind else { unreachable!() };
            let (found, reward) = (self.name(found), self.name_or_quest(reward));
            self.error(*value, format!("This gives back a {found} array, so write REWARD {reward}{}", brackets(&found)));
            return;
        }
        *value = self.convert(*value, reward, &format!("The REWARD of {name}"));
        self.hand_over(*value, None);
    }

    fn name_or_quest(&self, type_name: Id) -> Name {
        self.tree.name(type_name).cloned().unwrap_or("QUEST".into())
    }

    // Expressions

    /// Same as expr, for a place where the name of a QUEST is fine too. It then
    /// stands for the QUEST itself, instead of for calling it.
    fn quest_or(&mut self, id: Id) -> Type {
        self.quest_fits = Some(id);
        self.expr(id)
    }

    /// Check a value, and that it fits where it is going.
    fn convert_new(&mut self, id: Id, wanted: Type, what: &str) -> Id {
        // With a mistake in the place it goes to, a QUEST could still be right
        if wanted == UNKNOWN || self.types.is_quest(wanted) {
            self.quest_or(id);
        } else {
            self.expr(id);
        }
        self.convert(id, wanted, what)
    }

    /// Check that a value fits where it is going, converting it if needed.
    fn convert(&mut self, id: Id, wanted: Type, what: &str) -> Id {
        let found = self.tree.ty(id);
        if found == UNKNOWN || wanted == UNKNOWN || found == wanted {
            return id;
        }
        if (found, wanted) == (GOLD, SILVER) {
            return self.converted(id, SILVER);
        }
        if found == NONE && self.types.chest(wanted).is_some() {
            self.tree[id].ty = wanted;
            return id;
        }
        let (gets, needs) = (self.name(found), self.name(wanted));
        let is_call = matches!(self.tree[id].kind, Kind::Call { .. });
        let message = if is_call && self.types.is_quest(wanted) {
            format!("{what} needs {needs} but got {gets}{}", self.quest_tip(id))
        } else if found == NOTHING {
            format!("{} has no REWARD, so it has no value to use", self.name_of(id))
        } else if found == NONE {
            format!("Only a CHEST can be NONE, but {} is {needs}", what.replace("The ", "the "))
        } else {
            let mut tip = match (found, wanted) {
                (SILVER, GOLD) => ". Use GOLD(...) to drop the decimals".into(),
                (SONG, GOLD | SILVER) | (GOLD | SILVER | FATE, SONG) => format!(". Use {needs}(...) to convert it"),
                _ => String::new(),
            };
            if let (Kind::Name { name, .. }, Shape::Quest(_, reward)) = (&self.tree[id].kind, self.types.shape(found)) {
                if *reward == wanted {
                    tip = format!(". Call it with {name}(...)");
                }
            }
            format!("{what} needs {needs} but got {gets}{tip}")
        };
        self.error(id, message);
        id
    }

    fn converted(&mut self, value: Id, ty: Type) -> Id {
        let (place, file) = (self.tree.place(value), self.tree[value].file);
        let new = self.tree.add(place, file, Kind::Convert { value });
        self.tree[new].ty = ty;
        new
    }

    fn to_song(&mut self, id: Id) -> Id {
        if self.tree.ty(id) == SONG { id } else { self.converted(id, SONG) }
    }

    fn condition(&mut self, id: Id, what: &str) {
        let ty = self.expr(id);
        if ty != FATE && ty != UNKNOWN {
            let name = self.name(ty);
            self.error(id, format!("{what} needs a FATE (BLESSED or CURSED) but got {name}"));
        }
    }

    fn expr(&mut self, id: Id) -> Type {
        let mut kind = self.tree[id].kind.clone();
        let ty = match &mut kind {
            Kind::Num(text) => self.number(id, text),
            Kind::Text(_) => SONG,
            Kind::Bool(_) => FATE,
            Kind::Nothing => NONE,
            Kind::Name { symbol, quest, .. } => match self.find(id) {
                Found::Symbol(found) => {
                    *symbol = Some(found);
                    self.symbols[found].reads += 1;
                    self.symbols[found].ty
                }
                Found::Quest(found) => {
                    *quest = Some(found);
                    self.call(found);
                    self.kept.push(found);
                    self.quests[found].ty
                }
                _ => UNKNOWN,
            },
            Kind::Index { base, index } => {
                let ty = self.expr(*base);
                *index = self.convert_new(*index, GOLD, "An index");
                match self.types.item(ty) {
                    Some(item) => item,
                    None if ty == SONG || ty == UNKNOWN => ty,
                    None => self.error(id, format!("[ ] needs an array or a SONG, not {}", self.article(ty))),
                }
            }
            Kind::Field { base, name } => {
                let ty = self.expr(*base);
                self.field(id, ty, name)
            }
            Kind::Call { .. } => self.expr_call(id, &mut kind),
            Kind::Unary { op, operand } => {
                let ty = self.expr(*operand);
                let name = self.name(ty);
                match op {
                    Op::Not => {
                        if ty != FATE && ty != UNKNOWN {
                            self.error(id, format!("NOT needs a FATE but got {name}"));
                        }
                        FATE
                    }
                    _ if ty == UNKNOWN || ty.is_number() => ty,
                    _ => self.error(id, format!("- needs GOLD or SILVER but got {name}")),
                }
            }
            Kind::Binary { op, left, right } => {
                let types = (self.expr(*left), self.expr(*right));
                if types.0 == UNKNOWN || types.1 == UNKNOWN {
                    if op.is_math() { UNKNOWN } else { FATE }
                } else {
                    let result = self.binary_type(id, *op, types.0, types.1);
                    if *op == Op::Add && result == SONG {
                        (*left, *right) = (self.to_song(*left), self.to_song(*right));
                    } else if types.0.is_number() && types.1.is_number() && types.0 != types.1 {
                        *left = self.convert(*left, SILVER, "");
                        *right = self.convert(*right, SILVER, "");
                    }
                    result
                }
            }
            _ => UNKNOWN,
        };
        self.tree[id].kind = kind;
        self.tree[id].ty = ty;
        ty
    }

    fn number(&mut self, id: Id, text: &str) -> Type {
        if text.contains('.') {
            if text.parse::<f64>().is_ok_and(f64::is_finite) {
                return SILVER;
            }
            return self.error(id, "This number is too big for SILVER");
        }
        if text.parse::<u64>().is_ok_and(|value| value <= MAX_GOLD) {
            return GOLD;
        }
        self.error(id, format!("{text} is too big for GOLD. The biggest is {MAX_GOLD}"))
    }

    /// This QUEST is used, but one that only calls itself still isn't.
    fn call(&mut self, quest: QuestId) {
        let own = self.quest.map(|own| self.quests[own].origin.unwrap_or(own));
        self.quests[quest].is_called |= own != Some(quest);
    }

    fn field(&mut self, id: Id, base: Type, name: &str) -> Type {
        if base == UNKNOWN {
            return UNKNOWN;
        }
        let Some(chest) = self.types.chest(base) else {
            return self.error(id, format!("{} has no fields, so .{name} doesn't work here", self.article(base)));
        };
        if let Some(field) = chest.fields.iter().find(|field| &*field.name == name) {
            return field.ty;
        }
        let tip = suggest(name, chest.fields.iter().map(|field| field.name.to_string()));
        self.error(id, format!("{} has no field named {}{tip}", self.name(base), quoted(name)))
    }

    fn expr_call(&mut self, id: Id, kind: &mut Kind) -> Type {
        let Kind::Call { name, args, target, callee } = kind else { unreachable!() };
        if &**name == "ORACLE" {
            // The name of a type, which is known before the program runs
            if self.quest_or(args[0]) == NOTHING {
                let name = self.name_of(args[0]);
                self.error(args[0], format!("{name} has no REWARD, so there is no value with a type"));
            }
            return SONG;
        }
        if &**name == "GEMINI" {
            let found = self.expr(args[0]);
            return self.twin(args[0], found);
        }
        if let Some(wanted) = primitive(name) {
            let found = self.expr(args[0]);
            if found != UNKNOWN && !conversions(wanted).contains(&found) {
                let names: Vec<_> = conversions(wanted).iter().map(|ty| self.name(*ty)).collect();
                let (last, first) = names.split_last().unwrap();
                self.error(args[0], format!("{}(...) converts {} or {last}, not {}", self.name(wanted), first.join(", "), self.article(found)));
            }
            return wanted;
        }

        let found = self.called(id, name, target, callee);
        let (params, reward) = match &found {
            Found::Quest(quest) => (self.quests[*quest].params.clone(), self.quests[*quest].reward),
            Found::Holder(ty) => match self.types.shape(*ty) { Shape::Quest(params, reward) => (params.clone(), *reward), _ => unreachable!() },
            _ => (vec![], UNKNOWN),
        };
        for (i, &arg) in args.iter().enumerate() {
            match params.get(i) {
                Some(&wanted) if wanted == UNKNOWN || self.types.is_quest(wanted) => self.quest_or(arg),
                _ => self.expr(arg),
            };
        }
        match found {
            Found::Quest(mut quest) => {
                let has_all = self.check_count(id, *callee, args.len(), params.len());
                if !self.quests[quest].generics.is_empty() {
                    let copy = if has_all { self.copy_for(id, quest, args) } else { None };
                    *target = copy;
                    let Some(copy) = copy else { return reward };
                    quest = copy;
                }
                let (params, info) = (self.params_of(self.quests[quest].node), self.quests[quest].clone());
                for ((arg, &param), &wanted) in args.iter_mut().zip(&params).zip(&info.params) {
                    let what = format!("{} of {name}", quoted(&self.name_of(param)));
                    *arg = self.convert(*arg, wanted, &what);
                    self.hand_over(*arg, Some(param));
                }
                info.reward
            }
            Found::Holder(ty) => {
                self.check_count(id, *callee, args.len(), params.len());
                let shown = self.describe(callee.unwrap());
                for (i, (arg, &wanted)) in args.iter_mut().zip(&params).enumerate() {
                    *arg = self.convert(*arg, wanted, &format!("Value {} of {shown}", i + 1));
                    self.given.push((i, *arg, ty, self.file));
                }
                reward
            }
            Found::BuiltIn => self.native(id, name, args),
            _ => UNKNOWN,
        }
    }

    fn check_count(&mut self, id: Id, callee: Option<Id>, found: usize, wanted: usize) -> bool {
        if found != wanted {
            let name = self.describe(callee.unwrap_or(id));
            self.error(id, format!("{name} takes {} but got {found}", crate::text::count(wanted, "value")));
        }
        found == wanted
    }

    /// What a call runs
    fn called(&mut self, id: Id, name: &mut Name, target: &mut Option<QuestId>, callee: &mut Option<Id>) -> Found {
        if let Some(callee) = callee {
            let ty = self.expr(*callee);
            if self.types.is_quest(ty) {
                return Found::Holder(ty);
            }
            if ty != UNKNOWN {
                let shown = quoted(&self.describe(*callee));
                self.error(id, format!("{shown} is not a QUEST"));
            }
            return Found::Wrong;
        }
        let shown = quoted(name);
        let mut symbol = self.in_scopes(name);
        let mut is_outside = false;
        if symbol.is_none() {
            match self.outside(id, name) {
                Err(()) => return Found::Wrong,
                Ok(Some(Outside::BuiltIn)) => {
                    if let Some((_, own)) = name.rsplit_once('.') {
                        *name = own.into();
                    }
                    return Found::BuiltIn;
                }
                Ok(Some(Outside::Node(node))) => {
                    if let Kind::Quest { info: Some(quest), .. } = self.tree[node].kind {
                        *target = Some(quest);
                        self.call(quest);
                        return Found::Quest(quest);
                    }
                    symbol = self.symbol_of(node);
                    if symbol.is_none() && matches!(self.tree[node].kind, Kind::Var { .. }) && self.is_holder(node) {
                        let line = self.tree[node].line;
                        self.error(id, format!("{shown} is not declared yet, that is on line {line}"));
                        return Found::Wrong;
                    }
                    is_outside = true;
                }
                Ok(None) => {}
            }
        }
        if let Some(symbol) = symbol {
            let ty = self.symbols[symbol].ty;
            if ty == UNKNOWN {
                self.symbols[symbol].reads += 1;
                return Found::Wrong;
            }
            if self.types.is_quest(ty) {
                self.symbols[symbol].reads += 1;
                let (place, file) = (self.tree.place(id), self.tree[id].file);
                let holder = self.tree.add(place, file, Kind::Name { name: name.clone(), symbol: Some(symbol), quest: None });
                self.tree[holder].ty = ty;
                *callee = Some(holder);
                return Found::Holder(ty);
            }
        }
        if symbol.is_some() || is_outside {
            self.error(id, format!("{shown} is not a QUEST"));
        } else if let Some(file) = library::file_with(name) {
            self.error(id, format!("{name} is in {}. {}", path_of(file), how_to_use(name, file)));
        } else {
            let mut options = self.outside_names(|kind| matches!(kind, Kind::Quest { .. }));
            options.extend(library::plain_quests().map(String::from));
            self.unknown("QUEST", id, options);
        }
        Found::Wrong
    }

    fn twin(&mut self, id: Id, found: Type) -> Type {
        if found == UNKNOWN || self.types.item(found).is_some() || self.types.chest(found).is_some() {
            return found;
        }
        let tip = if found.is_primitive() { format!(". {} is always copied, so leave GEMINI out", self.name(found)) } else { String::new() };
        self.error(id, format!("GEMINI copies a CHEST or an array, not {}{tip}", self.article(found)))
    }

    /// A QUEST of basics.myth that is built into the compiler
    fn native(&mut self, id: Id, name: &str, args: &mut [Id]) -> Type {
        let (_, size, takes) = NATIVE.into_iter().find(|(own, ..)| *own == name).unwrap();
        let measures = name == "MEASURE";
        if args.len() != size {
            let wanted = crate::text::count(size, "value");
            self.error(id, format!("{name} takes {wanted} but got {}", args.len()));
            return if measures { GOLD } else { UNKNOWN };
        }
        let mut types: Vec<Type> = args.iter().map(|arg| self.tree.ty(*arg)).collect();
        for (&arg, found) in args.iter().zip(types.clone()) {
            let fits = if measures { found == SONG || self.types.item(found).is_some() } else { found.is_number() };
            if !fits && found != UNKNOWN {
                self.error(arg, format!("{name} takes {takes}, not {}", self.article(found)));
                types = vec![UNKNOWN];
            }
        }
        if measures {
            return GOLD;
        }
        if types.contains(&UNKNOWN) {
            return UNKNOWN;
        }
        let result = if types.contains(&SILVER) { SILVER } else { GOLD };
        for arg in args {
            *arg = self.convert(*arg, result, "");
        }
        result
    }

    fn binary_type(&mut self, id: Id, op: Op, left: Type, right: Type) -> Type {
        let both_numbers = left.is_number() && right.is_number();
        let (fits, result) = match op {
            _ if op.is_math() && both_numbers => (true, if left == right { left } else { SILVER }),
            Op::Add => ((left == SONG || right == SONG) && left.is_primitive() && right.is_primitive(), SONG),
            _ if op.is_math() => (false, UNKNOWN),
            Op::And | Op::Or => (left == FATE && right == FATE, FATE),
            Op::Eq | Op::Ne => {
                let is_chest = |ty: Type| self.types.chest(ty).is_some();
                (both_numbers || left == right && (left == SONG || left == FATE || is_chest(left))
                    || is_chest(left) && right == NONE || is_chest(right) && left == NONE, FATE)
            }
            _ => (both_numbers || left == SONG && right == SONG, FATE),
        };
        if fits {
            return result;
        }
        let message = format!("{} doesn't work between {} and {}", op.sign(), self.name(left), self.name(right));
        self.error(id, message);
        if op.is_math() { UNKNOWN } else { FATE }
    }

    // For messages

    fn article(&self, ty: Type) -> String {
        let name = self.name(ty);
        match self.types.shape(ty) {
            Shape::Array(_) => format!("an array ({name})"),
            Shape::Chest(_) => format!("a {name}"),
            _ => name,
        }
    }

    /// The source text of a place: p.items[...]
    fn describe(&self, id: Id) -> String {
        match &self.tree[id].kind {
            Kind::Field { base, name } => format!("{}.{name}", self.describe(*base)),
            Kind::Index { base, .. } => format!("{}[...]", self.describe(*base)),
            _ => self.tree.name(id).map_or("This".into(), |name| name.to_string()),
        }
    }

    /// yow = x(); runs x, while yow = x; is about the QUEST itself.
    fn quest_tip(&self, id: Id) -> &'static str {
        let is_call = matches!(self.tree[id].kind, Kind::Call { .. });
        if is_call { ". Leave the ( ) out to use the QUEST itself" } else { "" }
    }
}

/// As many [] as there are in the name of a type
fn brackets(name: &str) -> String {
    "[]".repeat(name.matches("[]").count())
}

/// The SUMMON for something in another file
fn how_to_use(name: &str, file: &str) -> String {
    let then = if file.contains('.') { format!("and write {file}.{name}") } else { "to use it".into() };
    format!("Write SUMMON \"{file}\"; at the top {then}")
}

fn suggest(name: &str, options: impl IntoIterator<Item = String>) -> String {
    // Capitals matter in a name, but are easy to get wrong
    let mut spelled: HashMap<String, String> = HashMap::new();
    for option in options {
        spelled.insert(option.to_lowercase(), option);
    }
    let close = closest(&name.to_lowercase(), spelled.keys().cloned());
    close.map_or(String::new(), |close| format!(". Did you mean {}?", quoted(&spelled[&close])))
}

/// The first file in a folder of the library or the project
pub fn first_in_folder(folder: &str, project: &[(Name, String)]) -> Option<String> {
    library::names().map(String::from).chain(project.iter().map(|(name, _)| name.to_string()))
        .find(|file| file.strip_prefix(folder).is_some_and(|rest| rest.starts_with('.')))
}

/// Does a text have ``QUEST name`` in it, outside texts and comments?
fn declares(source: &str, kind: &str, name: &str) -> bool {
    let in_word = |c: char| c == '_' || c.is_alphanumeric();
    source.match_indices(kind).any(|(at, _)| {
        let (before, after) = (&source[..at], &source[at + kind.len()..]);
        let rest = after.trim_start();
        let is_free = before.rfind(['?', '"']).map_or(true, |mark| before[mark..].contains('\n'));
        is_free && !before.ends_with(in_word) && rest.len() < after.len()
            && rest.strip_prefix(name).is_some_and(|rest| !rest.starts_with(in_word))
    })
}

// What the shape of the statements says about how they run

impl Tree {
    /// The number that a value always is, also as -5
    pub fn constant_number(&self, id: Id) -> Option<f64> {
        match &self[id].kind {
            Kind::Num(text) => text.parse().ok(),
            Kind::Convert { value } => self.constant_number(*value),
            Kind::Unary { op: Op::Sub, operand } => self.constant_number(*operand).map(|value| -value),
            _ => None,
        }
    }

    /// Can these statements never run to their end?
    pub fn always_bestows(&self, statements: &[Id]) -> bool {
        statements.iter().any(|id| self.never_ends(*id))
    }

    pub fn never_ends(&self, id: Id) -> bool {
        if let Some(known) = self.endless.borrow().get(&id) {
            return *known;
        }
        let found = self.find_never_ends(id);
        self.endless.borrow_mut().insert(id, found);
        found
    }

    fn find_never_ends(&self, id: Id) -> bool {
        match &self[id].kind {
            Kind::Bestow { .. } => true,
            Kind::Trial { branches, verdict: Some(verdict) } => {
                self.always_bestows(verdict) && branches.iter().all(|(_, body)| self.always_bestows(body))
            }
            // Every HEAD leaves by itself or shares the next block, so SLAIN has
            // to BESTOW, and no HEAD may go to the end of the HYDRA with a CHOP.
            Kind::Hydra { heads, slain: Some(slain), .. } => {
                self.always_bestows(slain) && !self.has_jump(slain, Jump::Chop) && !heads.iter()
                    .any(|head| self.blocks(*head).iter().any(|body| self.has_jump(body, Jump::Chop)))
            }
            Kind::Prophecy { condition, body } => {
                matches!(self[*condition].kind, Kind::Bool(true)) && !self.has_jump(body, Jump::Stop)
            }
            _ => false,
        }
    }

    /// Does a block always end in CHOP, STOP, SKIP or BESTOW?
    pub fn leaves(&self, block: &[Id]) -> bool {
        block.iter().any(|&id| match &self[id].kind {
            Kind::Jump(_) => true,
            Kind::Trial { verdict: Some(_), .. } => self.never_ends(id) || self.blocks(id).iter().all(|inner| self.leaves(inner)),
            _ => self.never_ends(id),
        })
    }

    /// Is there a STOP or CHOP in here that belongs to the block around it?
    pub fn has_jump(&self, statements: &[Id], jump: Jump) -> bool {
        for &id in statements {
            let is_own = match &self[id].kind {
                Kind::Jump(word) if *word == jump => return true,
                Kind::Chrono { .. } | Kind::Hermes { .. } | Kind::Prophecy { .. } => jump == Jump::Stop,
                Kind::Hydra { .. } => jump == Jump::Chop,
                _ => false,
            };
            if is_own {
                continue;
            }
            let mut blocks = self.blocks(id);
            if let Kind::Hydra { heads, .. } = &self[id].kind {
                blocks.extend(heads.iter().flat_map(|head| self.blocks(*head)));
            }
            if blocks.iter().any(|block| self.has_jump(block, jump)) {
                return true;
            }
            if self.never_ends(id) {
                return false; // nothing after this can run
            }
        }
        false
    }
}
