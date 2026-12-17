(module
  (memory (export "memory") 1 128)
  (func (export "transform") (param $n i32)
    (local $i i32)
    (block $done
      (loop $repeat
        (br_if $done (i32.ge_u (local.get $i) (local.get $n)))
        (f64.store offset=8
          (i32.mul (local.get $i) (i32.const 16))
          (f64.mul (f64.load offset=8 (i32.mul (local.get $i) (i32.const 16))) (f64.const 2)))
        (local.set $i (i32.add (local.get $i) (i32.const 1)))
        (br $repeat)))))
