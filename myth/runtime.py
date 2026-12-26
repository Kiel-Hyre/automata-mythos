"""
The WebAssembly functions every compiled Mythos program carries with it.

They are written here in the WebAssembly text format, one instruction per
line, and read by ``load_runtime``.

How values are kept in memory:
  SONG   [byte length: i32] [UTF-8 bytes]
  array  [item count: i32] [4 bytes for the collector] [items]
  CHEST  the fields, one after another. When some of them are addresses it
         starts like an array of those: [how many: i32] [4 bytes] [addresses]
A value of these types is the address of that block. Address 0 holds a zero,
so it reads as an empty SONG and as an empty array. For a CHEST it means NONE.

The 8 bytes in front of a block belong to the collector, see $collect. First
in memory come the texts of the program, then the roots, then the blocks.
"""
from .wasm import Function

SCRATCH_END = 96  # numbers are written backwards from here, down to 16
LETTERS = 96  # a SONG for each of the first 128 characters, 8 bytes apart
DATA_START = LETTERS + 128 * 8
RUNS = 8  # the address of the first free run of memory is kept here
MEMORY_SIZE = 1 << 28  # 256 MB
ROOTS_SIZE = 1 << 20  # room for the addresses that waiting QUESTs still use
COLLECT_EVERY = 1 << 20  # bytes to hand out before looking for unused ones

# Reasons for calling $fail. mythos.mjs has the message for each one.
FAILURES = {
    'DIVIDE_BY_ZERO': 1,
    'OUT_OF_RANGE': 2,
    'NONE_FIELD': 3,
    'BAD_SIZE': 4,
    'OUT_OF_MEMORY': 5,
    'NEGATIVE_POWER': 6,
    'NOT_GOLD': 7,
    'NOT_SILVER': 8,
    'NOT_FATE': 9,
    'DAY_TOO_SMALL': 10,
    'TOO_BIG': 11,
    'GOLD_OVERFLOW': 12,
    'SILVER_OVERFLOW': 13,
    'NO_ANSWER': 14,
    'TOO_DEEP': 15,
    'NO_QUEST': 16,
    'STOPPED': 17,
}

IMPORTS = '''
echo (param $song i32)
offer (result i32)
pow (param $a f64) (param $b f64) (result f64)
fail (param $code i32) (param $line i32) (param $col i32) (param $song i32)
'''

SOURCE = '''
;; Gives out $size bytes. Uses up the free run that it is in, then the next
;; one, and when there are none left the end of the memory.
func $alloc (param $size i32) (result i32) (local $at i32)
  local.get $size
  i32.const MEMORY_SIZE
  i32.gt_u
  if $huge
    call $no_memory
  end
  ;; 8 bytes more for the collector, rounded up to a multiple of 8
  local.get $size
  i32.const 15
  i32.add
  i32.const -8
  i32.and
  local.set $size
  global.get $budget
  local.get $size
  i32.sub
  global.set $budget
  loop $next
    local.get $size
    global.get $limit
    global.get $free
    i32.sub
    i32.le_u
    if $fits
      global.get $free
      local.tee $at
      local.get $size
      i32.store
      local.get $at
      local.get $size
      i32.add
      global.set $free
      local.get $at
      i32.const 8
      i32.add
      return
    end
    call $close_run
    i32.const RUNS
    i32.load
    local.tee $at
    if $another
      i32.const RUNS
      local.get $at
      i32.load offset=4
      i32.store
      local.get $at
      global.set $free
      local.get $at
      local.get $at
      i32.load
      i32.add
      global.set $limit
      br $next
    end
  end
  global.get $heap
  local.tee $at
  local.get $size
  i32.add
  call $grow
  local.get $at
  local.get $size
  i32.store
  local.get $at
  i32.const 8
  i32.add

;; What is left of the free run waits for the next collection
func $close_run
  global.get $free
  global.get $limit
  i32.lt_u
  if $rest
    global.get $free
    global.get $limit
    global.get $free
    i32.sub
    i32.store
  end
  i32.const 0
  global.set $free
  i32.const 0
  global.set $limit

func $grow (param $end i32)
  local.get $end
  global.set $heap
  local.get $end
  memory.size
  i32.const 65536
  i32.mul
  i32.gt_u
  if $full
    ;; ask for what is needed plus a quarter more, so growing stays rare
    local.get $end
    local.get $end
    i32.const 2
    i32.shr_u
    i32.add
    call $ask_memory
    i32.const -1
    i32.eq
    if $refused
      local.get $end
      call $ask_memory
      i32.const -1
      i32.eq
      if $refused_again
        call $no_memory
      end
    end
  end

func $ask_memory (param $end i32) (result i32)
  local.get $end
  i32.const 16
  i32.shr_u
  i32.const 1
  i32.add
  memory.size
  i32.sub
  memory.grow

;; The collector gives back every block that nothing can reach any more. It
;; starts at the roots: the variables outside every QUEST, and the addresses
;; that each waiting QUEST has put in its frame (see $enter). It only runs at
;; the start of a QUEST and of each round of a loop. There, everything that is
;; still needed is in one of those two places.
;;
;; In front of each block is its size. Two bits of that, which are always 0
;; because sizes are a multiple of 8, tell more: 1 is for blocks that were
;; reached, and 2 for blocks that have addresses in them.
func $collect (local $at i32) (local $end i32)
  call $close_run
  call $mark_globals
  global.get $roots_start
  local.set $at
  block $done
    loop $next
      local.get $at
      global.get $roots
      i32.ge_u
      br_if $done
      local.get $at
      i32.load
      call $mark
      local.get $at
      i32.const 4
      i32.add
      local.set $at
      br $next
    end
  end
  ;; go through the blocks that still have to be looked into
  block $all_done
    loop $next_block
      global.get $queue
      local.tee $at
      i32.eqz
      br_if $all_done
      local.get $at
      i32.load offset=4
      global.set $queue
      local.get $at
      local.get $at
      i32.load
      i32.const 4
      i32.mul
      i32.add
      local.set $end
      block $block_done
        loop $next_address
          local.get $at
          local.get $end
          i32.ge_u
          br_if $block_done
          local.get $at
          i32.load offset=8
          call $mark
          local.get $at
          i32.const 4
          i32.add
          local.set $at
          br $next_address
        end
      end
      br $next_block
    end
  end
  call $sweep
  call $next_budget
  global.set $budget

;; Remember that a block is reached, and put it in the queue when it has
;; addresses. The queue is a chain through the second number of each block.
func $mark (param $at i32) (local $size i32)
  local.get $at
  global.get $heap_start
  i32.lt_u
  if $not_a_block
    return
  end
  local.get $at
  i32.const 8
  i32.sub
  i32.load
  local.tee $size
  i32.const 1
  i32.and
  if $known
    return
  end
  local.get $at
  i32.const 8
  i32.sub
  local.get $size
  i32.const 1
  i32.or
  i32.store
  local.get $size
  i32.const 2
  i32.and
  if $has_addresses
    local.get $at
    global.get $queue
    i32.store offset=4
    local.get $at
    global.set $queue
  end

;; Makes free runs of every block that wasn't reached. A run looks like
;; [size: i32] [address of the next run: i32]. Returns the bytes still in use.
func $sweep (result i32) (local $at i32) (local $size i32) (local $run i32) (local $last i32) (local $before i32) (local $live i32)
  i32.const RUNS
  local.tee $last
  i32.const 0
  i32.store
  global.get $heap_start
  local.set $at
  block $done
    loop $next
      local.get $at
      global.get $heap
      i32.ge_u
      br_if $done
      local.get $at
      i32.load
      i32.const -8
      i32.and
      local.set $size
      local.get $at
      i32.load
      i32.const 1
      i32.and
      if $reached
        local.get $at
        local.get $at
        i32.load
        i32.const 1
        i32.sub
        i32.store
        local.get $live
        local.get $size
        i32.add
        local.set $live
        i32.const 0
        local.set $run
      else
        ;; the tests write over it here
        local.get $run
        if $joins
          local.get $run
          local.get $run
          i32.load
          local.get $size
          i32.add
          i32.store
        else
          local.get $at
          local.tee $run
          local.get $size
          i32.store
          local.get $run
          i32.const 0
          i32.store offset=4
          local.get $last
          local.tee $before
          local.get $run
          i32.store
          local.get $run
          i32.const 4
          i32.add
          local.set $last
        end
      end
      local.get $at
      local.get $size
      i32.add
      local.set $at
      br $next
    end
  end
  ;; when the last run goes up to the end, the end can move back
  local.get $run
  if $open_end
    local.get $before
    i32.const 0
    i32.store
    local.get $run
    global.set $heap
  end
  local.get $live

;; Collect again when as much is handed out as there is in use now, so that
;; the work stays in balance. Sooner when the memory is almost full.
func $next_budget (param $live i32) (result i32) (local $room i32)
  i32.const MEMORY_SIZE
  global.get $heap
  i32.sub
  i32.const 1
  i32.shr_u
  local.tee $room
  local.get $live
  local.get $room
  local.get $live
  i32.lt_u
  select
  local.tee $live
  i32.const COLLECT_EVERY
  local.get $live
  i32.const COLLECT_EVERY
  i32.gt_u
  select

;; A QUEST that uses addresses keeps them in a frame, for the collector
func $enter (param $size i32) (result i32) (local $frame i32)
  global.get $roots
  local.tee $frame
  local.get $size
  i32.add
  global.set $roots
  global.get $roots
  global.get $roots_start
  i32.sub
  i32.const ROOTS_SIZE
  i32.gt_u
  if $too_deep
    i32.const TOO_DEEP
    i32.const 0
    i32.const 0
    i32.const 0
    call $fail
    unreachable
  end
  local.get $frame

func $has_addresses (param $at i32)
  local.get $at
  i32.const 8
  i32.sub
  local.get $at
  i32.const 8
  i32.sub
  i32.load
  i32.const 2
  i32.or
  i32.store

;; GEMINI: copies a block and everything that can be reached from it. While it is
;; busy, the originals have the bit of $mark, and the free 4 bytes in front of
;; each of them say where its copy is. So what is there twice is copied once,
;; and a circle ends. In front of a copy is the next original, which makes a
;; chain of everything that still has to be looked into. $alloc never collects,
;; so nothing can disappear halfway.
func $twin (param $first i32) (result i32) (local $old i32) (local $at i32) (local $end i32)
  local.get $first
  global.get $heap_start
  i32.lt_u
  if $not_a_block
    local.get $first
    return
  end
  i32.const 0
  global.set $last_twin
  local.get $first
  call $twin_block
  drop
  local.get $first
  local.set $old
  block $done
    loop $next
      local.get $old
      i32.eqz
      br_if $done
      local.get $old
      call $before
      local.set $at
      local.get $old
      i32.const 8
      i32.sub
      i32.load
      i32.const 2
      i32.and
      if $has_addresses
        local.get $at
        local.get $at
        i32.load
        i32.const 4
        i32.mul
        i32.add
        local.set $end
        block $block_done
          loop $next_address
            local.get $at
            local.get $end
            i32.ge_u
            br_if $block_done
            local.get $at
            local.get $at
            i32.load offset=8
            call $twin_block
            i32.store offset=8
            local.get $at
            i32.const 4
            i32.add
            local.set $at
            br $next_address
          end
        end
      end
      local.get $old
      call $before
      call $before
      local.set $old
      br $next
    end
  end
  ;; go through the chain once more to take the bits away
  local.get $first
  local.set $old
  block $clean
    loop $next_bit
      local.get $old
      i32.eqz
      br_if $clean
      local.get $old
      i32.const 8
      i32.sub
      local.tee $at
      local.get $at
      i32.load
      i32.const 1
      i32.sub
      i32.store
      local.get $old
      call $before
      call $before
      local.set $old
      br $next_bit
    end
  end
  local.get $first
  call $before

;; What the free 4 bytes in front of a block say
func $before (param $at i32) (result i32)
  local.get $at
  i32.const 4
  i32.sub
  i32.load

;; Where the copy of this block is. Makes it when there is none yet
func $twin_block (param $old i32) (result i32) (local $size i32) (local $new i32)
  local.get $old
  global.get $heap_start
  i32.lt_u
  if $not_a_block
    local.get $old
    return
  end
  local.get $old
  i32.const 8
  i32.sub
  i32.load
  local.tee $size
  i32.const 1
  i32.and
  if $known
    local.get $old
    call $before
    return
  end
  local.get $size
  i32.const -8
  i32.and
  i32.const 8
  i32.sub
  call $alloc
  local.tee $new
  local.get $old
  local.get $size
  i32.const -8
  i32.and
  i32.const 8
  i32.sub
  memory.copy
  local.get $new
  i32.const 8
  i32.sub
  local.get $size
  i32.store
  local.get $new
  i32.const 4
  i32.sub
  i32.const 0
  i32.store
  local.get $old
  i32.const 8
  i32.sub
  local.get $size
  i32.const 1
  i32.or
  i32.store
  local.get $old
  i32.const 4
  i32.sub
  local.get $new
  i32.store
  global.get $last_twin
  if $not_the_first
    global.get $last_twin
    i32.const 4
    i32.sub
    local.get $old
    i32.store
  end
  local.get $new
  global.set $last_twin
  local.get $new

;; This can happen anywhere, so there is only a line when the library is busy
func $no_memory
  i32.const OUT_OF_MEMORY
  global.get $call_line
  global.get $call_col
  i32.const 0
  call $fail
  unreachable

func $new_block (param $size i32) (result i32) (local $at i32)
  local.get $size
  call $alloc
  local.tee $at
  i32.const 0
  local.get $size
  memory.fill
  local.get $at

func $new_array (param $count i64) (param $item_size i32) (param $line i32) (param $col i32) (result i32) (local $at i32)
  local.get $count
  i64.const 100000000
  i64.gt_u
  if $bad
    i32.const BAD_SIZE
    local.get $line
    local.get $col
    local.get $count
    call $gold_to_song
    call $fail
    unreachable
  end
  local.get $count
  i32.wrap_i64
  local.get $item_size
  i32.mul
  i32.const 8
  i32.add
  call $new_block
  local.tee $at
  local.get $count
  i32.wrap_i64
  i32.store
  local.get $at

func $item_at (param $array i32) (param $index i64) (param $item_size i32) (param $line i32) (param $col i32) (result i32)
  local.get $index
  local.get $array
  i32.load
  i64.extend_i32_u
  i64.ge_u
  if $bad
    i32.const OUT_OF_RANGE
    local.get $line
    local.get $col
    local.get $index
    call $gold_to_song
    call $fail
    unreachable
  end
  local.get $array
  i32.const 8
  i32.add
  local.get $index
  i32.wrap_i64
  local.get $item_size
  i32.mul
  i32.add

func $open_chest (param $chest i32) (param $line i32) (param $col i32) (result i32)
  local.get $chest
  i32.eqz
  if $none
    i32.const NONE_FIELD
    local.get $line
    local.get $col
    i32.const 0
    call $fail
    unreachable
  end
  local.get $chest

;; Whole numbers that no longer fit would silently start again at the other end,
;; so every sum looks at its answer. Adding went wrong when both numbers have
;; the same sign and the answer has the other one.
func $gold_add (param $a i64) (param $b i64) (param $line i32) (param $col i32) (result i64) (local $answer i64)
  local.get $a
  local.get $b
  i64.add
  local.tee $answer
  local.get $a
  i64.xor
  local.get $answer
  local.get $b
  i64.xor
  i64.and
  i64.const 0
  i64.lt_s
  if $wrong
    local.get $line
    local.get $col
    call $gold_overflow
  end
  local.get $answer

func $gold_sub (param $a i64) (param $b i64) (param $line i32) (param $col i32) (result i64) (local $answer i64)
  local.get $a
  local.get $b
  i64.sub
  local.tee $answer
  local.get $a
  i64.xor
  local.get $a
  local.get $b
  i64.xor
  i64.and
  i64.const 0
  i64.lt_s
  if $wrong
    local.get $line
    local.get $col
    call $gold_overflow
  end
  local.get $answer

func $gold_mul (param $a i64) (param $b i64) (param $line i32) (param $col i32) (result i64) (local $answer i64)
  local.get $a
  local.get $b
  i64.mul
  local.set $answer
  ;; two numbers of up to 32 bits always fit
  local.get $a
  i64.const 2147483648
  i64.add
  local.get $b
  i64.const 2147483648
  i64.add
  i64.or
  i64.const 4294967296
  i64.lt_u
  if $small
    local.get $answer
    return
  end
  local.get $a
  i64.const -1
  i64.eq
  if $negate
    i64.const 0
    local.get $b
    local.get $line
    local.get $col
    call $gold_sub
    return
  end
  local.get $a
  i64.eqz
  if $nothing
    i64.const 0
    return
  end
  local.get $answer
  local.get $a
  i64.div_s
  local.get $b
  i64.ne
  if $wrong
    local.get $line
    local.get $col
    call $gold_overflow
  end
  local.get $answer

func $gold_overflow (param $line i32) (param $col i32)
  i32.const GOLD_OVERFLOW
  local.get $line
  local.get $col
  i32.const 0
  call $fail
  unreachable

;; every answer in SILVER goes through here, so there is no inf or nan
func $silver_check (param $answer f64) (param $line i32) (param $col i32) (result f64)
  local.get $answer
  local.get $answer
  f64.sub
  f64.const 0
  f64.ne
  if $wrong
    i32.const SILVER_OVERFLOW
    i32.const NO_ANSWER
    local.get $answer
    local.get $answer
    f64.eq
    select
    local.get $line
    local.get $col
    i32.const 0
    call $fail
    unreachable
  end
  local.get $answer

func $gold_div (param $a i64) (param $b i64) (param $line i32) (param $col i32) (result i64)
  local.get $b
  local.get $line
  local.get $col
  call $not_zero
  local.get $b
  i64.const -1
  i64.eq
  if $negate (result i64)
    i64.const 0
    local.get $a
    local.get $line
    local.get $col
    call $gold_sub
  else
    local.get $a
    local.get $b
    i64.div_s
  end

func $gold_mod (param $a i64) (param $b i64) (param $line i32) (param $col i32) (result i64)
  local.get $b
  local.get $line
  local.get $col
  call $not_zero
  local.get $a
  local.get $b
  i64.rem_s

func $not_zero (param $b i64) (param $line i32) (param $col i32)
  local.get $b
  i64.eqz
  if $zero
    i32.const DIVIDE_BY_ZERO
    local.get $line
    local.get $col
    i32.const 0
    call $fail
    unreachable
  end

func $silver_div (param $a f64) (param $b f64) (param $line i32) (param $col i32) (result f64)
  local.get $b
  f64.const 0
  f64.eq
  if $zero
    i64.const 0
    local.get $line
    local.get $col
    call $not_zero
  end
  local.get $a
  local.get $b
  f64.div

func $silver_mod (param $a f64) (param $b f64) (param $line i32) (param $col i32) (result f64)
  local.get $a
  local.get $a
  local.get $b
  local.get $line
  local.get $col
  call $silver_div
  f64.trunc
  local.get $b
  f64.mul
  f64.sub

func $gold_pow (param $base i64) (param $power i64) (param $line i32) (param $col i32) (result i64) (local $result i64)
  local.get $power
  i64.const 0
  i64.lt_s
  if $negative
    i32.const NEGATIVE_POWER
    local.get $line
    local.get $col
    i32.const 0
    call $fail
    unreachable
  end
  i64.const 1
  local.set $result
  block $done
    loop $next
      local.get $power
      i64.eqz
      br_if $done
      local.get $power
      i64.const 1
      i64.and
      i32.wrap_i64
      if $odd
        local.get $result
        local.get $base
        local.get $line
        local.get $col
        call $gold_mul
        local.set $result
      end
      local.get $power
      i64.const 1
      i64.shr_u
      local.tee $power
      i64.eqz
      br_if $done
      local.get $base
      local.get $base
      local.get $line
      local.get $col
      call $gold_mul
      local.set $base
      br $next
    end
  end
  local.get $result

func $silver_to_gold (param $value f64) (param $line i32) (param $col i32) (result i64)
  local.get $value
  f64.abs
  f64.const 9223372036854775807
  f64.lt
  i32.eqz
  if $bad
    i32.const TOO_BIG
    local.get $line
    local.get $col
    local.get $value
    call $silver_to_song
    call $fail
    unreachable
  end
  local.get $value
  i64.trunc_f64_s

func $put (param $byte i32)
  global.get $cursor
  i32.const 1
  i32.sub
  global.set $cursor
  global.get $cursor
  local.get $byte
  i32.store8

func $put_number (param $value i64)
  loop $next
    local.get $value
    i64.const 10
    i64.rem_u
    i32.wrap_i64
    i32.const 48
    i32.add
    call $put
    local.get $value
    i64.const 10
    i64.div_u
    local.tee $value
    i64.eqz
    i32.eqz
    br_if $next
  end

func $take_scratch (result i32) (local $at i32) (local $size i32)
  i32.const SCRATCH_END
  global.get $cursor
  i32.sub
  local.tee $size
  i32.const 4
  i32.add
  call $alloc
  local.tee $at
  local.get $size
  i32.store
  local.get $at
  i32.const 4
  i32.add
  global.get $cursor
  local.get $size
  memory.copy
  i32.const SCRATCH_END
  global.set $cursor
  local.get $at

func $gold_to_song (param $value i64) (result i32) (local $negative i32)
  local.get $value
  i64.const 0
  i64.lt_s
  local.tee $negative
  if $flip
    i64.const 0
    local.get $value
    i64.sub
    local.set $value
  end
  local.get $value
  call $put_number
  local.get $negative
  if $sign
    i32.const 45
    call $put
  end
  call $take_scratch

func $silver_to_song (param $value f64) (result i32) (local $negative i32) (local $power i64) (local $whole i64) (local $part i64) (local $digits i32)
  local.get $value
  f64.const 0
  f64.lt
  local.set $negative
  local.get $value
  f64.abs
  local.set $value
  ;; from 1e15 up, write it as 1.5e+20
  local.get $value
  f64.const 1e15
  f64.ge
  if $scientific
    loop $shrink
      local.get $value
      f64.const 10
      f64.div
      local.set $value
      local.get $power
      i64.const 1
      i64.add
      local.set $power
      local.get $value
      f64.const 9.999995
      f64.ge
      br_if $shrink
    end
  end
  local.get $value
  f64.floor
  i64.trunc_f64_s
  local.set $whole
  local.get $value
  local.get $value
  f64.floor
  f64.sub
  f64.const 100000
  f64.mul
  f64.nearest
  i64.trunc_f64_s
  local.tee $part
  i64.const 100000
  i64.eq
  if $carry
    i64.const 0
    local.set $part
    local.get $whole
    i64.const 1
    i64.add
    local.set $whole
  end
  local.get $power
  i64.eqz
  i32.eqz
  if $exponent
    local.get $power
    call $put_number
    i32.const 43
    call $put
    i32.const 101
    call $put
  end
  ;; no minus sign on something that shows as 0.0
  local.get $whole
  local.get $part
  i64.add
  i64.eqz
  if $nothing
    i32.const 0
    local.set $negative
  end
  ;; drop zeros from the end, but keep one digit after the dot
  i32.const 5
  local.set $digits
  block $trimmed
    loop $trim
      local.get $digits
      i32.const 1
      i32.eq
      br_if $trimmed
      local.get $part
      i64.const 10
      i64.rem_u
      i64.eqz
      i32.eqz
      br_if $trimmed
      local.get $part
      i64.const 10
      i64.div_u
      local.set $part
      local.get $digits
      i32.const 1
      i32.sub
      local.set $digits
      br $trim
    end
  end
  loop $fraction
    local.get $part
    i64.const 10
    i64.rem_u
    i32.wrap_i64
    i32.const 48
    i32.add
    call $put
    local.get $part
    i64.const 10
    i64.div_u
    local.set $part
    local.get $digits
    i32.const 1
    i32.sub
    local.tee $digits
    br_if $fraction
  end
  i32.const 46
  call $put
  local.get $whole
  call $put_number
  local.get $negative
  if $sign
    i32.const 45
    call $put
  end
  call $take_scratch

func $song_join (param $a i32) (param $b i32) (result i32) (local $at i32) (local $a_size i32) (local $b_size i32)
  local.get $a
  i32.load
  local.set $a_size
  local.get $b
  i32.load
  local.set $b_size
  local.get $a_size
  local.get $b_size
  i32.add
  i32.const 4
  i32.add
  call $alloc
  local.tee $at
  local.get $a_size
  local.get $b_size
  i32.add
  i32.store
  local.get $at
  i32.const 4
  i32.add
  local.get $a
  i32.const 4
  i32.add
  local.get $a_size
  memory.copy
  local.get $at
  i32.const 4
  i32.add
  local.get $a_size
  i32.add
  local.get $b
  i32.const 4
  i32.add
  local.get $b_size
  memory.copy
  local.get $at

;; below zero when $a comes first, zero when equal, above zero otherwise
func $song_compare (param $a i32) (param $b i32) (result i32) (local $i i32) (local $size i32) (local $diff i32)
  local.get $a
  i32.load
  local.get $b
  i32.load
  local.get $a
  i32.load
  local.get $b
  i32.load
  i32.lt_u
  select
  local.set $size
  block $done
    loop $next
      local.get $i
      local.get $size
      i32.ge_u
      br_if $done
      local.get $a
      local.get $i
      i32.add
      i32.load8_u offset=4
      local.get $b
      local.get $i
      i32.add
      i32.load8_u offset=4
      i32.sub
      local.tee $diff
      if $different
        local.get $diff
        return
      end
      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $next
    end
  end
  local.get $a
  i32.load
  local.get $b
  i32.load
  i32.sub

;; UTF-8 uses 1 to 4 bytes per character, and only the first byte of each
;; character is not of the form 10xxxxxx, so counting those counts characters
func $song_length (param $song i32) (result i64) (local $i i32) (local $count i64)
  block $done
    loop $next
      local.get $i
      local.get $song
      i32.load
      i32.ge_u
      br_if $done
      local.get $song
      local.get $i
      i32.add
      i32.load8_u offset=4
      call $starts_character
      if $first
        local.get $count
        i64.const 1
        i64.add
        local.set $count
      end
      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $next
    end
  end
  local.get $count

func $starts_character (param $byte i32) (result i32)
  local.get $byte
  i32.const 192
  i32.and
  i32.const 128
  i32.ne

;; the one-character SONG that starts at byte $from
func $song_character (param $song i32) (param $from i32) (result i32) (local $to i32) (local $at i32)
  local.get $song
  local.get $from
  i32.add
  i32.load8_u offset=4
  local.tee $to
  i32.const 128
  i32.lt_u
  if $has_a_place
    i32.const LETTERS
    local.get $to
    i32.const 8
    i32.mul
    i32.add
    local.tee $at
    i32.const 1
    i32.store
    local.get $at
    local.get $to
    i32.store8 offset=4
    local.get $at
    return
  end
  local.get $from
  local.set $to
  block $done
    loop $next
      local.get $to
      i32.const 1
      i32.add
      local.tee $to
      local.get $song
      i32.load
      i32.ge_u
      br_if $done
      local.get $song
      local.get $to
      i32.add
      i32.load8_u offset=4
      call $starts_character
      i32.eqz
      br_if $next
    end
  end
  local.get $to
  local.get $from
  i32.sub
  i32.const 4
  i32.add
  call $alloc
  local.tee $at
  local.get $to
  local.get $from
  i32.sub
  i32.store
  local.get $at
  i32.const 4
  i32.add
  local.get $song
  local.get $from
  i32.add
  i32.const 4
  i32.add
  local.get $to
  local.get $from
  i32.sub
  memory.copy
  local.get $at

func $song_at (param $song i32) (param $index i64) (param $line i32) (param $col i32) (result i32) (local $i i32) (local $count i64)
  block $missing
    loop $next
      local.get $i
      local.get $song
      i32.load
      i32.ge_u
      br_if $missing
      local.get $song
      local.get $i
      i32.add
      i32.load8_u offset=4
      call $starts_character
      if $first
        local.get $count
        local.get $index
        i64.eq
        if $found
          local.get $song
          local.get $i
          call $song_character
          return
        end
        local.get $count
        i64.const 1
        i64.add
        local.set $count
      end
      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $next
    end
  end
  i32.const OUT_OF_RANGE
  local.get $line
  local.get $col
  local.get $index
  call $gold_to_song
  call $fail
  unreachable

;; adds the digits from byte $from on to the end of $value. Leaves where it
;; stopped in $stopped, and 10 to the power of the digits read in $scale
func $read_digits (param $song i32) (param $from i32) (param $value f64) (result f64) (local $digit i32)
  f64.const 1
  global.set $scale
  block $done
    loop $next
      local.get $song
      local.get $from
      call $byte_at
      i32.const 48
      i32.sub
      local.tee $digit
      i32.const 9
      i32.gt_u
      br_if $done
      local.get $value
      f64.const 10
      f64.mul
      local.get $digit
      i64.extend_i32_u
      f64.convert_i64_s
      f64.add
      local.set $value
      global.get $scale
      f64.const 10
      f64.mul
      global.set $scale
      local.get $from
      i32.const 1
      i32.add
      local.set $from
      br $next
    end
  end
  local.get $from
  global.set $stopped
  local.get $value

func $byte_at (param $song i32) (param $i i32) (result i32)
  local.get $i
  local.get $song
  i32.load
  i32.ge_u
  if $past_end
    i32.const 0
    return
  end
  local.get $song
  local.get $i
  i32.add
  i32.load8_u offset=4

func $skip_spaces (param $song i32) (param $i i32) (result i32)
  loop $next
    local.get $song
    local.get $i
    call $byte_at
    i32.const 32
    i32.eq
    if $space
      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $next
    end
  end
  local.get $i

func $song_to_silver (param $song i32) (param $line i32) (param $col i32) (result f64) (local $i i32) (local $negative i32) (local $value f64)
  local.get $song
  i32.const 0
  call $skip_spaces
  local.set $i
  local.get $song
  local.get $i
  call $byte_at
  i32.const 45
  i32.eq
  local.tee $negative
  if $minus
    local.get $i
    i32.const 1
    i32.add
    local.set $i
  end
  local.get $song
  local.get $i
  f64.const 0
  call $read_digits
  local.set $value
  local.get $song
  global.get $stopped
  call $byte_at
  i32.const 46
  i32.eq
  if $fraction
    ;; read on as if the dot wasn't there, then divide once at the end
    global.get $stopped
    i32.const 1
    i32.add
    local.set $i
    local.get $song
    local.get $i
    local.get $value
    call $read_digits
    global.get $scale
    f64.div
    local.set $value
  end
  local.get $i
  global.get $stopped
  i32.eq
  local.get $song
  global.get $stopped
  call $skip_spaces
  local.get $song
  i32.load
  i32.ne
  i32.or
  if $bad
    i32.const NOT_SILVER
    local.get $line
    local.get $col
    local.get $song
    call $fail
    unreachable
  end
  local.get $value
  f64.neg
  local.get $value
  local.get $negative
  select
  local.get $line
  local.get $col
  call $silver_check

func $song_to_gold (param $song i32) (param $line i32) (param $col i32) (result i64) (local $i i32) (local $from i32) (local $negative i32) (local $value i64) (local $digit i32)
  local.get $song
  i32.const 0
  call $skip_spaces
  local.tee $i
  local.set $from
  local.get $song
  local.get $i
  call $byte_at
  i32.const 45
  i32.eq
  local.tee $negative
  if $minus
    local.get $i
    i32.const 1
    i32.add
    local.tee $i
    local.set $from
  end
  block $done
    loop $next
      local.get $song
      local.get $i
      call $byte_at
      i32.const 48
      i32.sub
      local.tee $digit
      i32.const 9
      i32.gt_u
      br_if $done
      ;; would one more digit go past the biggest GOLD?
      local.get $value
      i64.const 9223372036854775807
      local.get $digit
      i64.extend_i32_u
      i64.sub
      i64.const 10
      i64.div_s
      i64.gt_s
      if $overflow
        i32.const TOO_BIG
        local.get $line
        local.get $col
        local.get $song
        call $fail
        unreachable
      end
      local.get $value
      i64.const 10
      i64.mul
      local.get $digit
      i64.extend_i32_u
      i64.add
      local.set $value
      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $next
    end
  end
  local.get $i
  local.get $from
  i32.eq
  local.get $song
  local.get $i
  call $skip_spaces
  local.get $song
  i32.load
  i32.ne
  i32.or
  if $bad
    i32.const NOT_GOLD
    local.get $line
    local.get $col
    local.get $song
    call $fail
    unreachable
  end
  i64.const 0
  local.get $value
  i64.sub
  local.get $value
  local.get $negative
  select

func $song_to_fate (param $song i32) (param $blessed i32) (param $cursed i32) (param $line i32) (param $col i32) (result i32)
  local.get $song
  local.get $blessed
  call $song_compare
  i32.eqz
  if $yes
    i32.const 1
    return
  end
  local.get $song
  local.get $cursed
  call $song_compare
  if $bad
    i32.const NOT_FATE
    local.get $line
    local.get $col
    local.get $song
    call $fail
    unreachable
  end
  i32.const 0

;; These are QUESTs of the library that have no block, see library/std

func $std.os.stop (param $why i32) (param $line i32) (param $col i32)
  i32.const STOPPED
  local.get $line
  local.get $col
  local.get $why
  call $fail
  unreachable

func $std.math.root (param $x f64) (param $line i32) (param $col i32) (result f64)
  local.get $x
  f64.sqrt
  local.get $line
  local.get $col
  call $silver_check

func $std.math.floor (param $x f64) (param $line i32) (param $col i32) (result i64)
  local.get $x
  f64.floor
  local.get $line
  local.get $col
  call $silver_to_gold

func $std.math.ceiling (param $x f64) (param $line i32) (param $col i32) (result i64)
  local.get $x
  f64.ceil
  local.get $line
  local.get $col
  call $silver_to_gold

func $std.math.round (param $x f64) (param $line i32) (param $col i32) (result i64) (local $whole f64)
  local.get $x
  f64.trunc
  local.set $whole
  local.get $x
  local.get $whole
  f64.sub
  f64.abs
  f64.const 0.5
  f64.ge
  if $up
    local.get $whole
    f64.const 1
    local.get $x
    f64.copysign
    f64.add
    local.set $whole
  end
  local.get $whole
  local.get $line
  local.get $col
  call $silver_to_gold

;; The bytes of UTF-8 after the first one have 6 bits of the number each
func $more_bits (param $song i32) (param $i i32) (param $code i32) (result i32)
  local.get $code
  i32.const 64
  i32.mul
  local.get $song
  local.get $i
  i32.add
  i32.load8_u offset=4
  i32.const 63
  i32.and
  i32.or

func $std.string.code (param $text i32) (param $line i32) (param $col i32) (result i64) (local $byte i32) (local $size i32) (local $i i32)
  local.get $text
  i32.load
  i32.eqz
  if $empty
    i32.const OUT_OF_RANGE
    local.get $line
    local.get $col
    i64.const 0
    call $gold_to_song
    call $fail
    unreachable
  end
  local.get $text
  i32.load8_u offset=4
  local.set $byte
  block $known
    local.get $byte
    i32.const 128
    i32.lt_u
    br_if $known
    i32.const 1
    local.set $size
    local.get $byte
    i32.const 224
    i32.ge_u
    if $three
      i32.const 2
      local.set $size
    end
    local.get $byte
    i32.const 240
    i32.ge_u
    if $four
      i32.const 3
      local.set $size
    end
    ;; the first byte starts with as many ones as there are bytes
    local.get $byte
    i32.const 63
    local.get $size
    i32.shr_u
    i32.and
    local.set $byte
    loop $next
      local.get $text
      local.get $i
      i32.const 1
      i32.add
      local.tee $i
      local.get $byte
      call $more_bits
      local.set $byte
      local.get $i
      local.get $size
      i32.lt_u
      br_if $next
    end
  end
  local.get $byte
  i64.extend_i32_u

;; The number was looked at in string.myth, so it is one that exists
func $std.string.encode (param $number i64) (param $line i32) (param $col i32) (result i32) (local $code i32) (local $at i32) (local $size i32) (local $i i32)
  local.get $number
  i32.wrap_i64
  local.tee $code
  i32.const 128
  i32.lt_u
  if $has_a_place
    i32.const LETTERS
    local.get $code
    i32.const 8
    i32.mul
    i32.add
    local.tee $at
    i32.const 1
    i32.store
    local.get $at
    local.get $code
    i32.store8 offset=4
    local.get $at
    return
  end
  i32.const 1
  local.get $code
  i32.const 2048
  i32.ge_u
  i32.add
  local.get $code
  i32.const 65536
  i32.ge_u
  i32.add
  local.tee $size
  i32.const 5
  i32.add
  call $alloc
  local.tee $at
  local.get $size
  i32.const 1
  i32.add
  i32.store
  ;; the last byte first
  local.get $size
  local.set $i
  loop $next
    local.get $at
    local.get $i
    i32.add
    local.get $code
    i32.const 63
    i32.and
    i32.const 128
    i32.or
    i32.store8 offset=4
    local.get $code
    i32.const 6
    i32.shr_u
    local.set $code
    local.get $i
    i32.const 1
    i32.sub
    local.tee $i
    br_if $next
  end
  local.get $at
  local.get $code
  i32.const 65408
  local.get $size
  i32.shr_u
  i32.const 255
  i32.and
  i32.or
  i32.store8 offset=4
  local.get $at
'''


def number(text):
    text = str(FAILURES.get(text, globals().get(text, text)))
    return int(text) if text.lstrip('-').isdigit() else float(text)


def read_header(line, function):
    """Read ``(param $a i32) (result i64) (local $b f64)`` into a function."""
    for part in line.split('(')[1:]:
        kind, *rest = part.strip(' )').split()
        if kind == 'result':
            function.result = rest[0]
        else:
            getattr(function, kind + 's').append(tuple(rest))
    return function


def read_instruction(line):
    op, *args = line.split()
    if op in ('block', 'loop', 'if') and len(args) > 1:
        return op, args[0], args[2].strip(')')
    if args and args[0].startswith('offset='):
        return op, int(args[0][7:])
    if op.endswith('.const'):
        value = number(args[0])
        return op, float(value) if op == 'f64.const' else value
    return (op, *args)


def load_runtime(memory=MEMORY_SIZE):
    """Return ``(imports, functions)``."""
    source = SOURCE.replace('MEMORY_SIZE', str(memory))
    lines = [line.split(';;')[0].strip() for line in source.splitlines()]
    functions = []
    for line in filter(None, lines):
        if line.startswith('func '):
            functions.append(read_header(line, Function(line.split()[1])))
        else:
            functions[-1].body.append(read_instruction(line))
    imports = [
        ('mythos', line.split()[0], read_header(line, Function('$' + line.split()[0])))
        for line in IMPORTS.strip().splitlines()]
    return imports, functions
