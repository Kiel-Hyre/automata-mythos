//! The types that a Mythos value can have.

use std::collections::HashMap;

use crate::nodes::{Id, Name};

/// How one value is held in WebAssembly
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Wasm { I32, I64, F64 }

impl Wasm {
    pub fn name(self) -> &'static str {
        match self { Wasm::I32 => "i32", Wasm::I64 => "i64", Wasm::F64 => "f64" }
    }
}

/// The number of a type. Two types that are the same have the same number.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct Type(u32);

pub const GOLD: Type = Type(0);
pub const SILVER: Type = Type(1);
pub const SONG: Type = Type(2);
pub const FATE: Type = Type(3);
pub const NONE: Type = Type(4);
/// What a QUEST without REWARD gives back
pub const NOTHING: Type = Type(5);
/// After an error, to avoid reporting it twice
pub const UNKNOWN: Type = Type(6);

const SIMPLE: [&str; 7] = ["GOLD", "SILVER", "SONG", "FATE", "NONE", "nothing", "unknown"];

impl Type {
    /// GOLD, SILVER, SONG or FATE
    pub fn is_primitive(self) -> bool {
        self.0 < 4
    }

    pub fn is_number(self) -> bool {
        self == GOLD || self == SILVER
    }
}

pub fn primitive(name: &str) -> Option<Type> {
    SIMPLE[..4].iter().position(|simple| *simple == name).map(|i| Type(i as u32))
}

#[derive(Clone, PartialEq, Eq, Hash, Debug)]
pub enum Shape {
    Simple(&'static str),
    Array(Type),
    /// What it takes and what it gives back. In WebAssembly a value is its
    /// place in the table of the module. Place 0 is empty.
    Quest(Vec<Type>, Type),
    /// The number of a ChestType
    Chest(usize),
}

pub struct ChestType {
    pub node: Id,
    /// As messages show it
    pub name: String,
    pub fields: Vec<Field>,
    // Filled in by place_fields, see runtime.rs for what it looks like
    pub byte_size: u32,
    pub address_count: u32,
}

pub struct Field {
    pub name: Name,
    pub var: Id,
    pub ty: Type,
    pub constant: bool,
    pub offset: u32,
}

pub struct Types {
    shapes: Vec<Shape>,
    known: HashMap<Shape, Type>,
    pub chests: Vec<ChestType>,
}

impl Default for Types {
    fn default() -> Self {
        let shapes = SIMPLE.iter().map(|name| Shape::Simple(name)).collect();
        Types { shapes, known: HashMap::new(), chests: vec![] }
    }
}

impl Types {
    fn find(&mut self, shape: Shape) -> Type {
        if let Some(&known) = self.known.get(&shape) {
            return known;
        }
        let new = Type(self.shapes.len() as u32);
        self.shapes.push(shape.clone());
        self.known.insert(shape, new);
        new
    }

    pub fn shape(&self, ty: Type) -> &Shape {
        &self.shapes[ty.0 as usize]
    }

    pub fn array(&mut self, item: Type) -> Type {
        self.find(Shape::Array(item))
    }

    pub fn array_of(&mut self, item: Type, depth: usize) -> Type {
        (0..if item == UNKNOWN { 0 } else { depth }).fold(item, |ty, _| self.array(ty))
    }

    pub fn quest(&mut self, params: Vec<Type>, reward: Type) -> Type {
        self.find(Shape::Quest(params, reward))
    }

    pub fn add_chest(&mut self, node: Id, name: String) -> Type {
        self.chests.push(ChestType { node, name, fields: vec![], byte_size: 0, address_count: 0 });
        self.find(Shape::Chest(self.chests.len() - 1))
    }

    pub fn chest(&self, ty: Type) -> Option<&ChestType> {
        match self.shape(ty) { Shape::Chest(i) => Some(&self.chests[*i]), _ => None }
    }

    pub fn chest_mut(&mut self, ty: Type) -> &mut ChestType {
        match self.shapes[ty.0 as usize] { Shape::Chest(i) => &mut self.chests[i], _ => unreachable!() }
    }

    pub fn field(&self, ty: Type, name: &str) -> Option<&Field> {
        self.chest(ty)?.fields.iter().find(|field| &*field.name == name)
    }

    /// The type of one item, for an array
    pub fn item(&self, ty: Type) -> Option<Type> {
        match self.shape(ty) { Shape::Array(item) => Some(*item), _ => None }
    }

    pub fn is_quest(&self, ty: Type) -> bool {
        matches!(self.shape(ty), Shape::Quest(..))
    }

    /// The type of what is in an array, also when that has arrays in it
    pub fn innermost(&self, mut ty: Type) -> Type {
        while let Some(item) = self.item(ty) {
            ty = item;
        }
        ty
    }

    /// How many [] a type has
    pub fn depth(&self, ty: Type) -> usize {
        self.item(ty).map_or(0, |item| 1 + self.depth(item))
    }

    /// None is for nothing at all
    pub fn wasm(&self, ty: Type) -> Option<Wasm> {
        match ty { GOLD => Some(Wasm::I64), SILVER => Some(Wasm::F64), NOTHING => None, _ => Some(Wasm::I32) }
    }

    /// Is a value of this type the address of a block of memory?
    pub fn is_address(&self, ty: Type) -> bool {
        ty == SONG || matches!(self.shape(ty), Shape::Array(_) | Shape::Chest(_))
    }

    /// Bytes that one value takes inside an array or a CHEST
    pub fn size(&self, ty: Type) -> u32 {
        if self.wasm(ty) == Some(Wasm::I32) { 4 } else { 8 }
    }

    /// The type as messages show it
    pub fn name(&self, ty: Type) -> String {
        match self.shape(ty) {
            Shape::Simple(name) => name.to_string(),
            Shape::Array(item) => self.name(*item) + "[]",
            Shape::Quest(params, reward) => {
                let params: Vec<_> = params.iter().map(|param| self.name(*param)).collect();
                format!("{}({})", self.holder(*reward), params.join(", "))
            }
            Shape::Chest(i) => self.chests[*i].name.clone(),
        }
    }

    /// What to write before the name of a variable that holds a QUEST
    pub fn holder(&self, reward: Type) -> String {
        if reward == NOTHING { "QUEST".into() } else { format!("QUEST<{}>", self.name(reward)) }
    }

    /// Give each field its place. Addresses go first, because then the
    /// collector only needs to know how many there are.
    pub fn place_fields(&mut self, ty: Type) {
        let sizes: Vec<_> = self.chest(ty).unwrap().fields.iter()
            .map(|field| (self.is_address(field.ty), self.size(field.ty))).collect();
        let addresses = sizes.iter().filter(|(is_address, _)| *is_address).count() as u32;
        let mut offset = if addresses > 0 { 8 } else { 0 };
        let chest = self.chest_mut(ty);
        chest.address_count = addresses;
        for now in [true, false] {
            for (field, &(is_address, size)) in chest.fields.iter_mut().zip(&sizes) {
                if is_address == now {
                    field.offset = u32::next_multiple_of(offset, size);
                    offset = field.offset + size;
                }
            }
        }
        chest.byte_size = offset;
    }
}
