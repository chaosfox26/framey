"use strict";
/* What every api-*.test.js file needs: a page with fy-api.js loaded, and small helpers. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { makeDom, ROOT, TOK } = require("./harness");
const { test: t, run } = require("./in-order")();

const fresh = options => makeDom(Object.assign({ loadFiles: ["fy-api.js"] }, options));
const flush = () => new Promise(r => setImmediate(r));
const wait = ms => new Promise(r => setTimeout(r, ms));
const json = v => JSON.parse(JSON.stringify(v));
const shown = e => e.document.querySelectorAll('[role="status"]');
const withDispose = (e, id, dispose) => e.window.__bindFramey(id, "tok-" + id + "-0000", { name: id, short: id }).register({ render() {}, dispose });

module.exports = { assert, fs, path, makeDom, ROOT, TOK, t, run, fresh, flush, wait, json, shown, withDispose };
