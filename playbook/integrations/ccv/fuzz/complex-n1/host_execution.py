"""Execute both allocator branches and all uchar API inputs against an independent formula."""
import subprocess
from source_graph import expected_api


def run_host(output, plan):
    values = ",\n".join("{" + ",".join(str(expected_api(n, failure, plan)) + "U" for n in range(256)) + "}"
                         for failure in (False, True))
    source = """#include <assert.h>
#include <stdio.h>
static unsigned char storage;
static unsigned outstanding, fail_alloc;
#define malloc n1_malloc
#define free n1_free
#include "ws/input/src/ext_b50.c"
#undef malloc
#undef free
unsigned provider(unsigned char n) { return 3U * n + 5U; }
void *n1_malloc(unsigned long n) {
 assert(n == 1UL && outstanding == 0U);
 if (fail_alloc) return (void *)0;
 outstanding = 1U; return &storage;
}
void n1_free(void *p) { assert(p == &storage && outstanding == 1U); outstanding = 0U; }
static const unsigned expected[2][256] = {""" + values + """};
int main(void) {
 unsigned failure, n;
 for (failure = 0; failure < 2U; ++failure) {
  fail_alloc = failure;
  for (n = 0; n < 256U; ++n) {
   unsigned actual = api((unsigned char)n);
   if (actual != expected[failure][n]) return 1;
   assert(outstanding == 0U);
  }
 }
 assert(rec_even(0U) == 1U);
 assert(rec_odd(0U) == """ + str(1 + plan["choices"]["constants"]["leaf_a"]) + """U);
 puts("512 API cases; success/NULL malloc branches; no outstanding allocation");
 return 0;
}
"""
    driver = output / "host-driver.c"
    driver.write_text(source)
    command = ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
               str(driver), "-o", str(output / "host-driver")]
    compiled = subprocess.run(command, capture_output=True, text=True, timeout=60)
    (output / "host-compile.log").write_text(compiled.stdout + compiled.stderr)
    compiled.check_returncode()
    result = subprocess.run([str(output / "host-driver")], capture_output=True, text=True, timeout=30)
    (output / "host-execution.log").write_text(result.stdout + result.stderr)
    result.check_returncode()
    return {"command": command, "cases": 512, "sanitizers": ["address", "undefined"], "stdout": result.stdout}
