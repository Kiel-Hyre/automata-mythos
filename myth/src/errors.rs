//! The one error type that every phase of the compiler reports.

use std::rc::Rc;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Code {
    Lexical,
    Syntax,
    Semantic,
    /// From the linter, the program still runs
    Warning,
}

impl Code {
    pub fn name(self) -> &'static str {
        match self {
            Code::Lexical => "lexical",
            Code::Syntax => "syntax",
            Code::Semantic => "semantic",
            Code::Warning => "warning",
        }
    }
}

/// A mistake in a program, at a line and column that count from 1.
#[derive(Clone, Debug)]
pub struct MythError {
    pub code: Code,
    /// The name of the file it is in, without .myth
    pub file: Rc<str>,
    pub line: u32,
    pub col: u32,
    pub message: String,
}
