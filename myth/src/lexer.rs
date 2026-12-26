//! Lexer: turns the text of a program into tokens.
//!
//! It goes through the text once, from left to right, and looks at the next
//! character to know what starts there: a name, a number, a "text", a comment
//! or a sign like `|<|`.

use std::rc::Rc;

use crate::errors::{Code, MythError};
use crate::text::quoted;

macro_rules! tokens {
    ($($name:ident $text:literal $description:literal)*) => {
        #[derive(Clone, Copy, PartialEq, Eq, Debug)]
        #[repr(u8)]
        pub enum Tok { $($name),* }

        impl Tok {
            pub const ALL: &'static [Tok] = &[$(Tok::$name),*];

            /// What the page shows as the type of a token
            pub fn name(self) -> &'static str {
                match self { $(Tok::$name => $text),* }
            }

            pub fn description(self) -> &'static str {
                match self { $(Tok::$name => $description),* }
            }
        }
    };
}

tokens! {
    Num "NUM" "num-literal"
    Text "TEXT" "text-literal"
    Id "ID" "identifier"
    Bool "BOOL" "reserved word"
    As "AS" "reserved word"
    And "AND_OP" "reserved word"
    Bestow "BESTOW" "reserved word"
    Chest "CHEST" "reserved word"
    Chop "CHOP" "reserved word"
    Chrono "CHRONO" "reserved word"
    Day "DAY" "reserved word"
    Echo "ECHO" "reserved word"
    Fate "FATE" "reserved word"
    Future "FUTURE" "reserved word"
    Gemini "GEMINI" "reserved word"
    Gold "GOLD" "reserved word"
    Head "HEAD" "reserved word"
    Hermes "HERMES" "reserved word"
    Hydra "HYDRA" "reserved word"
    In "IN" "reserved word"
    None "NONE" "reserved word"
    Not "NOT_OP" "reserved word"
    Offer "OFFER" "reserved word"
    Olympus "OLYMPUS" "reserved word"
    Or "OR_OP" "reserved word"
    Oracle "ORACLE" "reserved word"
    Pandora "PANDORA" "reserved word"
    Past "PAST" "reserved word"
    Prophecy "PROPHECY" "reserved word"
    Quest "QUEST" "reserved word"
    Retrial "RETRIAL" "reserved word"
    Reward "REWARD" "reserved word"
    Silver "SILVER" "reserved word"
    Skip "SKIP" "reserved word"
    Slain "SLAIN" "reserved word"
    Song "SONG" "reserved word"
    Stop "STOP" "reserved word"
    Summon "SUMMON" "reserved word"
    Trial "TRIAL" "reserved word"
    Verdict "VERDICT" "reserved word"
    OpColumn "OPCOLUMN" "open-column"
    ClColumn "CLCOLUMN" "close-column"
    OpPar "OPPAR" "open-parenthesis"
    ClPar "CLPAR" "close-parenthesis"
    OpBrack "OPBRACK" "open-brack"
    ClBrack "CLBRACK" "close-brack"
    OpCurl "OPCURL" "open-curl"
    ClCurl "CLCURL" "close-curl"
    Colon "COLON" "colon"
    Semicolon "SEMICOLON" "semicolon"
    Comma "COMMA" "comma"
    Dot "DOT" "dot"
    Plus "PLUS_OP" "plus-operator"
    Minus "MINUS_OP" "minus-operator"
    Product "PRODUCT_OP" "product-operator"
    Div "DIV_OP" "div-operator"
    Mod "MOD_OP" "mod-operator"
    Pow "POW_OP" "pow-operator"
    Gt "GT_OP" "gt-operator"
    Lt "LT_OP" "lt-operator"
    Gte "GTE_OP" "gte-operator"
    Lte "LTE_OP" "lte-operator"
    Ne "NE_OP" "ne-operator"
    Eq "EQ_OP" "eq-operator"
    Assign "ASSIGN" "assign"
    AddAssign "ADD_ASSIGN" "add-assign"
    SubAssign "SUB_ASSIGN" "sub-assign"
    MulAssign "MUL_ASSIGN" "mul-assign"
    DivAssign "DIV_ASSIGN" "div-assign"
    ModAssign "MOD_ASSIGN" "mod-assign"
    PowAssign "POW_ASSIGN" "pow-assign"
    // Only the formatter sees these
    Comment "COMMENT" "comment"
    // Behind the last token, for the parser
    End "$end" "end"
}

impl Tok {
    /// A word that can't be the name of something
    pub fn is_reserved(self) -> bool {
        (Tok::As as u8..=Tok::Verdict as u8).contains(&(self as u8))
    }
}

/// Signs, the longest ones first so that `+=` isn't read as `+` and `=`
const SIGNS: [(&str, Tok); 31] = [
    ("|<|", Tok::OpColumn), ("|>|", Tok::ClColumn), ("+=", Tok::AddAssign), ("-=", Tok::SubAssign),
    ("*=", Tok::MulAssign), ("/=", Tok::DivAssign), ("%=", Tok::ModAssign), ("^=", Tok::PowAssign),
    (">=", Tok::Gte), ("<=", Tok::Lte), ("!=", Tok::Ne), ("==", Tok::Eq), ("(", Tok::OpPar),
    (")", Tok::ClPar), ("[", Tok::OpBrack), ("]", Tok::ClBrack), ("{", Tok::OpCurl),
    ("}", Tok::ClCurl), (":", Tok::Colon), (",", Tok::Comma), (";", Tok::Semicolon),
    (".", Tok::Dot), ("+", Tok::Plus), ("-", Tok::Minus), ("*", Tok::Product), ("/", Tok::Div),
    ("%", Tok::Mod), ("^", Tok::Pow), (">", Tok::Gt), ("<", Tok::Lt), ("=", Tok::Assign),
];

#[derive(Clone, Debug)]
pub struct Token {
    pub kind: Tok,
    pub value: Rc<str>,
    pub line: u32,
    /// Counted in characters, from 1
    pub col: u32,
    /// Where it starts in the whole text
    pub at: usize,
}

#[derive(Default)]
pub struct Tokens {
    pub tokens: Vec<Token>,
    pub comments: Vec<Token>,
    pub errors: Vec<MythError>,
}

struct Lexer<'a> {
    text: &'a [char],
    at: usize,
    line: u32,
    line_start: usize,
    file: Rc<str>,
    out: Tokens,
}

pub fn lex(source: &str, file: &Rc<str>) -> Tokens {
    let text: Vec<char> = source.chars().collect();
    let mut lexer = Lexer { text: &text, at: 0, line: 1, line_start: 0, file: file.clone(), out: Tokens::default() };
    while lexer.at < text.len() {
        lexer.next();
    }
    lexer.out
}

fn starts_name(c: char) -> bool {
    c == '_' || c.is_ascii_alphabetic()
}

fn in_name(c: char) -> bool {
    c == '_' || c.is_ascii_alphanumeric()
}

impl Lexer<'_> {
    fn next(&mut self) {
        match self.text[self.at] {
            ' ' | '\t' | '\r' => self.at += 1,
            '\n' => {
                self.at += 1;
                self.line += 1;
                self.line_start = self.at;
            }
            '?' if self.peek(1) == Some('?') => {
                let end = self.until(self.at, |c| c == '\n');
                let comment = self.token(Tok::Comment, end);
                self.out.comments.push(comment);
            }
            '?' if self.peek(1) == Some('*') => self.block_comment(),
            '"' => self.text(),
            c if c.is_ascii_digit() => self.number(),
            c if starts_name(c) => self.name(),
            c => self.sign(c),
        }
    }

    fn peek(&self, ahead: usize) -> Option<char> {
        self.text.get(self.at + ahead).copied()
    }

    /// The first place from here where this is so, or else the end.
    fn until(&self, from: usize, stop: impl Fn(char) -> bool) -> usize {
        (from..self.text.len()).find(|&i| stop(self.text[i])).unwrap_or(self.text.len())
    }

    /// Everything up to ``end`` as one token, and go on after it.
    fn token(&mut self, kind: Tok, end: usize) -> Token {
        let start = std::mem::replace(&mut self.at, end);
        let value: String = self.text[start..end].iter().collect();
        Token { kind, value: value.into(), line: self.line, col: self.col(start), at: start }
    }

    fn col(&self, at: usize) -> u32 {
        (at - self.line_start) as u32 + 1
    }

    fn error(&mut self, at: usize, message: String) {
        let (line, col) = (self.line, self.col(at));
        self.out.errors.push(MythError { code: Code::Lexical, file: self.file.clone(), line, col, message });
    }

    fn block_comment(&mut self) {
        let start = self.at;
        let end = (start + 2..self.text.len()).find(|&i| self.text[i..].starts_with(&['*', '?']));
        let Some(end) = end else {
            self.error(start, "This comment never ends. Close it with *?".into());
            self.at = self.text.len();
            return;
        };
        let comment = self.token(Tok::Comment, end + 2);
        for i in start..end {
            if self.text[i] == '\n' {
                self.line += 1;
                self.line_start = i + 1;
            }
        }
        self.out.comments.push(comment);
    }

    fn text(&mut self) {
        let mut end = self.at + 1;
        let mut wrong = vec![];
        loop {
            match (self.text.get(end), self.text.get(end + 1)) {
                (Some('"'), _) => break,
                (Some('\\'), Some(&c)) if c != '\n' => {
                    if !matches!(c, 'n' | 't' | '"' | '\\') {
                        wrong.push((end, c));
                    }
                    end += 2;
                }
                (None | Some('\\' | '\n' | '\r'), _) => {
                    self.error(self.at, "Text is missing its closing quotation mark (\")".into());
                    self.at = self.until(self.at, |c| c == '\n' || c == '\r');
                    return;
                }
                _ => end += 1,
            }
        }
        for (at, c) in wrong {
            self.error(at, format!("Unknown escape '\\{c}'. Use \\n, \\t, \\\" or \\\\"));
        }
        let text = self.token(Tok::Text, end + 1);
        self.out.tokens.push(text);
    }

    fn number(&mut self) {
        let is_digit = |c: Option<&char>| c.is_some_and(char::is_ascii_digit);
        let mut end = self.until(self.at, |c| !c.is_ascii_digit());
        if self.text.get(end) == Some(&'.') && is_digit(self.text.get(end + 1)) {
            end = self.until(end + 1, |c| !c.is_ascii_digit());
        }
        if self.text.get(end).is_some_and(|&c| starts_name(c)) {
            end = self.until(end, |c| !in_name(c));
            let start = self.at;
            let name = self.token(Tok::Id, end);
            self.error(start, format!("{} is not a number, and names can't start with a digit", quoted(&name.value)));
            return;
        }
        let number = self.token(Tok::Num, end);
        self.out.tokens.push(number);
    }

    fn name(&mut self) {
        let end = self.until(self.at, |c| !in_name(c));
        let mut token = self.token(Tok::Id, end);
        token.kind = kind_of(&token.value);
        self.out.tokens.push(token);
    }

    fn sign(&mut self, c: char) {
        let found = SIGNS.iter().find(|(sign, _)| {
            sign.chars().enumerate().all(|(i, part)| self.peek(i) == Some(part))
        });
        if let Some((sign, kind)) = found {
            let token = self.token(*kind, self.at + sign.len());
            self.out.tokens.push(token);
        } else {
            self.error(self.at, format!("Character not found {}", quoted(&c.to_string())));
            self.at += 1;
        }
    }
}

/// Is this word one of the language, or a name?
fn kind_of(word: &str) -> Tok {
    match word {
        "BLESSED" | "CURSED" => Tok::Bool,
        "AND" => Tok::And,
        "OR" => Tok::Or,
        "NOT" => Tok::Not,
        _ => Tok::ALL.iter().copied().find(|kind| kind.is_reserved() && kind.name() == word).unwrap_or(Tok::Id),
    }
}

/// The sign or word of a token that has only one way to write it.
pub fn sign_of(kind: Tok) -> &'static str {
    SIGNS.iter().find(|(_, other)| *other == kind).map_or("", |(sign, _)| sign)
}
