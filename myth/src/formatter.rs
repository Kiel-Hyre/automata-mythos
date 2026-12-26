//! Formatter: writes a program again with tidy spacing and indentation.
//!
//! It works on tokens instead of the syntax tree, because the tree has no
//! comments. It never adds, removes or changes a token, only the space between
//! them.

use crate::lexer::{Tok, Token};

const INDENT: &str = "  ";

fn opens(kind: Tok) -> bool {
    matches!(kind, Tok::OpPar | Tok::OpBrack | Tok::OpCurl)
}

fn closes(kind: Tok) -> bool {
    matches!(kind, Tok::ClPar | Tok::ClBrack | Tok::ClCurl)
}

/// A - after one of these is for subtracting, not for a negative number
fn ends_value(kind: Tok) -> bool {
    matches!(kind, Tok::Id | Tok::Num | Tok::Text | Tok::Bool | Tok::None | Tok::ClPar | Tok::ClBrack)
}

/// ECHO(x), but TRIAL (x)
fn is_callable(kind: Tok) -> bool {
    matches!(kind, Tok::Id | Tok::Echo | Tok::Offer | Tok::Gold | Tok::Silver | Tok::Song | Tok::Fate | Tok::Gemini
        | Tok::Oracle | Tok::Quest)
}

#[derive(Default)]
struct Formatter {
    lines: Vec<String>,
    line: String,
    /// The first word of every open block
    blocks: Vec<Tok>,
    /// The first token of this statement
    first: Option<Tok>,
    brackets: usize,
    /// The token before this one, comments don't count
    last: Option<Tok>,
    /// Was that a - that belongs to a number?
    last_sign: bool,
    before_last: Option<Tok>,
    /// How many < of QUEST<GOLD> or QUEST show<T> are open
    gives: usize,
    /// Was that a < or > of those?
    last_gives: bool,
    after_comment: bool,
    /// Is there a comment right before, in this statement?
    is_glued: bool,
    /// Where the previous item was in the source
    last_line: u32,
}

pub fn format(tokens: &[Token], comments: &[Token]) -> String {
    let mut items: Vec<&Token> = tokens.iter().chain(comments).collect();
    items.sort_by_key(|item| item.at);
    if items.is_empty() {
        return String::new();
    }
    // The first token after each item that isn't a comment
    let mut following: Vec<Option<&Token>> = vec![None; items.len()];
    for i in (1..items.len()).rev() {
        following[i - 1] = if items[i].kind == Tok::Comment { following[i] } else { Some(items[i]) };
    }
    let mut formatter = Formatter { last_line: 1, ..Formatter::default() };
    for (item, following) in items.into_iter().zip(following) {
        formatter.item(item, following);
    }
    formatter.end_line();
    formatter.lines.join("\n").trim_matches('\n').to_string() + "\n"
}

impl Formatter {
    fn item(&mut self, item: &Token, following: Option<&Token>) {
        let is_comment = item.kind == Tok::Comment;
        let is_inside = is_comment && !self.line.is_empty() && !item.value.contains('\n') && item.line == self.last_line
            && following.is_some_and(|next| next.line == item.line);
        if is_inside {
            // In the middle of a statement: GOLD hp = 5 ?* of 10 *? + more;
            if !self.last.is_some_and(opens) {
                self.line.push(' ');
            }
            self.line += &item.value;
            self.is_glued = true;
            return;
        }
        if is_comment { self.comment(item, following) } else { self.token(item) }
        self.is_glued = false;
        self.after_comment = is_comment;
        self.last_line = item.line + item.value.matches('\n').count() as u32;
    }

    // Lines

    fn end_line(&mut self) {
        if !self.line.is_empty() {
            self.lines.push(self.line.trim_end().to_string());
        }
        self.line.clear();
    }

    /// Begin a line, with the indentation that fits this token.
    fn start_line(&mut self, kind: Tok, following: Option<&Token>) {
        let mut depth: usize = self.blocks.iter().map(|&word| if word == Tok::Hydra { 2 } else { 1 }).sum();
        if self.first.is_none() {
            // HEAD and SLAIN stand one step outside the statements they hold
            if matches!(following.map_or(kind, |next| next.kind), Tok::Head | Tok::Slain) {
                depth = depth.saturating_sub(1);
            }
        } else if self.brackets > 0 {
            depth += self.brackets - usize::from(closes(kind));
        } else {
            depth += 1;
        }
        self.line = INDENT.repeat(depth);
    }

    /// Keep one empty line where the writer left some, but not after |<|.
    fn keep_blank_line(&mut self, item: &Token) {
        let opened = matches!(self.last, Some(Tok::OpColumn | Tok::Colon)) && !self.after_comment;
        if item.line > self.last_line + 1 && !self.lines.is_empty() && !opened {
            self.lines.push(String::new());
        }
    }

    // Items

    fn comment(&mut self, item: &Token, following: Option<&Token>) {
        let mut text = item.value.trim_end().to_string();
        if text.starts_with("??") && text[2..].starts_with(char::is_alphanumeric) {
            text.insert(2, ' ');
        }
        if text.contains('\n') {
            self.end_line();
            self.keep_blank_line(item);
            self.start_line(item.kind, following);
            // The other lines move along with the first one
            let moved = self.line.len() as i64 - (i64::from(item.col) - 1);
            for (i, line) in text.split('\n').enumerate() {
                if i == 0 {
                    self.line += line.trim_end();
                    continue;
                }
                let inside = line.chars().take_while(|c| c.is_whitespace()).count() as i64;
                let line = " ".repeat((inside + moved).max(0) as usize) + line.trim();
                self.line.push('\n');
                self.line += line.trim_end();
            }
        } else if self.last.is_some() && item.line == self.last_line {
            // Next to code, so it goes at the end of that line
            let line = if self.line.is_empty() { self.lines.last_mut().unwrap() } else { &mut self.line };
            *line += "  ";
            *line += &text;
        } else {
            self.end_line();
            self.keep_blank_line(item);
            self.start_line(item.kind, following);
            self.line += &text;
        }
        self.end_line();
    }

    fn token(&mut self, token: &Token) {
        let (kind, last) = (token.kind, self.last);
        let sign = kind == Tok::Minus && !last.is_some_and(ends_value);
        let opens_gives = kind == Tok::Lt && (last == Some(Tok::Quest) || last == Some(Tok::Id) && self.before_last == Some(Tok::Quest));
        let closes_gives = kind == Tok::Gt && self.gives > 0;
        if kind == Tok::ClColumn {
            self.close_block(token);
        } else if self.first.is_none() {
            // These go behind the line that was just finished
            let after_block = last == Some(Tok::ClColumn) && !self.after_comment;
            if after_block && matches!(kind, Tok::Retrial | Tok::Verdict) {
                self.line = self.lines.pop().unwrap() + " ";
            } else if (after_block || last == Some(Tok::Semicolon) && !self.after_comment) && kind == Tok::Semicolon {
                self.line = self.lines.pop().unwrap();
            } else {
                self.keep_blank_line(token);
                self.separate();
                self.start_line(kind, None);
            }
        } else if self.line.is_empty() || token.line > self.last_line && !matches!(kind, Tok::Semicolon | Tok::OpColumn) {
            // The writer broke this statement here, so keep it that way
            self.end_line();
            self.start_line(kind, None);
        } else {
            let after_glued = self.is_glued && !closes(kind) && !matches!(kind, Tok::Semicolon | Tok::Comma);
            if after_glued || !opens_gives && !closes_gives && self.needs_space(kind) {
                self.line.push(' ');
            }
        }
        if kind != Tok::ClColumn {
            self.line += &token.value;
        }

        self.first = self.first.or(Some(kind));
        self.brackets = self.brackets + usize::from(opens(kind)) - usize::from(closes(kind));
        self.gives = self.gives + usize::from(opens_gives) - usize::from(closes_gives);
        self.before_last = last;
        (self.last, self.last_sign, self.last_gives) = (Some(kind), sign, opens_gives || closes_gives);

        if kind == Tok::OpColumn {
            self.blocks.extend(self.first);
        }
        // The only colons are the ones after HEAD (...) and SLAIN
        if matches!(kind, Tok::OpColumn | Tok::ClColumn | Tok::Semicolon | Tok::Colon) {
            self.first = None;
            self.end_line();
        }
    }

    fn close_block(&mut self, token: &Token) {
        self.blocks.pop();
        if self.last == Some(Tok::OpColumn) && !self.after_comment {
            self.line = self.lines.pop().unwrap() + " ";
        } else {
            self.start_line(token.kind, None);
        }
        self.line += &token.value;
    }

    /// An empty line after every block at the top of the program
    fn separate(&mut self) {
        if self.blocks.is_empty() && self.last == Some(Tok::ClColumn) {
            let is_comment = |line: &&String| line.starts_with("??") || line.starts_with("?*");
            let place = self.lines.len() - self.lines.iter().rev().take_while(is_comment).count();
            if place > 0 && !self.lines[place - 1].is_empty() {
                self.lines.insert(place, String::new());
            }
        }
    }

    fn needs_space(&self, kind: Tok) -> bool {
        let last = self.last.unwrap();
        if matches!(kind, Tok::Semicolon | Tok::Comma | Tok::Dot | Tok::Colon | Tok::OpBrack) || closes(kind) {
            return false;
        }
        if opens(last) || last == Tok::Dot || self.last_sign {
            return false;
        }
        if self.last_gives && (last == Tok::Lt || kind == Tok::OpPar) {
            return false;
        }
        kind != Tok::OpPar || !is_callable(last)
    }
}
