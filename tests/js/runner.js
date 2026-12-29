"use strict";
// The small test runner these files share: name each check with t(), then run() them in order.
const tests = [];
const t = (name, fn) => tests.push([name, fn]);
const run = async () => {
  let pass = 0, fail = 0;
  for (const [name, fn] of tests) {
    try {
      await fn();
      pass++;
      console.log("ok   " + name);
    } catch (e) {
      fail++;
      console.log("FAIL " + name + "\n" + (e && e.stack || e));
    }
  }
  console.log(pass + " passed, " + fail + " failed, " + tests.length + " total");
  process.exit(fail || !tests.length ? 1 : 0);
};
module.exports = { t, run };
