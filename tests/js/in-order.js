/* Runs named checks one after another and prints each failure. Used by the test files that share a fixture. */
module.exports = () => {
  const tests = [];
  return {
    test: (name, fn) => tests.push([name, fn]),
    async run() {
      let pass = 0;
      for (const [name, fn] of tests) {
        try {
          await fn();
          pass++;
          console.log("ok   " + name);
        } catch (err) {
          console.log("FAIL " + name + "\n" + String((err && err.stack) || err));
        }
      }
      console.log("\n" + pass + " passed, " + (tests.length - pass) + " failed, " + tests.length + " total");
      process.exit(pass === tests.length ? 0 : 1);
    },
  };
};
