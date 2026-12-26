//! The Mythos compiler, for the myth command and the web page. Node loads this
//! as compiler.wasm, writes what it wants into memory and reads the answer
//! there, see compiler.mjs. It can't do anything else: it has no files, no
//! network and no other imports than a clock.

pub mod answer;
pub mod checker;
pub mod codegen;
pub mod compiler;
pub mod errors;
pub mod formatter;
pub mod lexer;
pub mod library;
pub mod linter;
pub mod nodes;
pub mod optimizer;
pub mod parser;
pub mod runtime;
pub mod text;
pub mod types;
pub mod wasm;

/// What compiler.mjs calls
#[cfg(target_arch = "wasm32")]
mod outside {
    #[link(wasm_import_module = "outside")]
    extern "C" {
        fn now() -> f64;
    }

    fn clock() -> f64 {
        unsafe { now() }
    }

    /// Room for what goes in
    #[no_mangle]
    pub extern "C" fn room(size: usize) -> *mut u8 {
        Box::leak(vec![0; size].into_boxed_slice()).as_mut_ptr()
    }

    /// Takes texts that each have their size in front, and gives back the size
    /// of the JSON, the size of the program, and then both of them.
    #[no_mangle]
    pub extern "C" fn answer(at: *mut u8, size: usize) -> *const u8 {
        let given = unsafe { std::slice::from_raw_parts(at, size) };
        let (mut asked, mut rest) = (vec![], given);
        while let Some((size, after)) = rest.split_first_chunk::<4>() {
            let (text, after) = after.split_at(u32::from_le_bytes(*size) as usize);
            asked.push(String::from_utf8_lossy(text).into_owned());
            rest = after;
        }
        let (json, program) = crate::answer::answer(&asked, clock);
        let mut out = vec![];
        for part in [json.as_bytes(), &program] {
            out.extend((part.len() as u32).to_le_bytes());
        }
        out.extend(json.as_bytes());
        out.extend(program);
        out.leak().as_ptr()
    }
}
