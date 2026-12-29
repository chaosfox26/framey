"use strict";
// The steps of a class component that chart libraries lean on, with made-up components.
const assert = require("node:assert/strict");
const path = require("node:path");
const { test } = require("node:test");
const { JSDOM } = require(path.join(process.env.FRAMEY_JSDOM || "", "node_modules/jsdom"));
const { createFrameyViewRuntime } = require("../../decky_runtime/compat/framey-view.js");

const setup = (t, options) => {
	const window = new JSDOM('<!doctype html><div id="app"></div>').window,
		box = window.document.getElementById("app"),
		view = createFrameyViewRuntime(window.document, options);
	t.after(() => {
		view.dispose();
		window.close();
	});
	return { ...view, R: view.React, h: view.React.createElement, box, root: view.ReactDOM.createRoot(box) };
};

test("a class may work out its state from its props before every drawing", t => {
	const { R, h, root, box } = setup(t);
	let chart;
	class Chart extends R.Component {
		constructor(props) {
			super(props);
			this.state = { zoom: 1 };
			chart = this;
		}
		static getDerivedStateFromProps(props, state) {
			return props.data === state.seen ? null : { seen: props.data, offset: { left: props.data.length } };
		}
		render() {
			return h("p", null, this.state.offset.left + " at " + this.state.zoom);
		}
	}
	root.render(h(Chart, { data: [1, 2] }));
	assert.equal(box.textContent, "2 at 1");
	root.render(h(Chart, { data: [1, 2, 3] }));
	assert.equal(box.textContent, "3 at 1");
	chart.setState({ zoom: 2 });
	assert.equal(box.textContent, "3 at 2");
	chart.setState({ seen: null, offset: { left: 99 } });
	assert.equal(box.textContent, "3 at 2", "it is asked after the plugin's own change too");
});

test("a class hears its earlier state, and what it noted just before the page changed", t => {
	const { R, h, root, box } = setup(t),
		heard = [];
	class List extends R.Component {
		constructor(props) {
			super(props);
			this.state = {};
		}
		static getDerivedStateFromProps({ rows }) {
			return { rows };
		}
		getSnapshotBeforeUpdate(props, state) {
			return [props.rows, state.rows, box.textContent];
		}
		componentDidUpdate(props, state, snapshot) {
			heard.push([props.rows, state.rows, snapshot, box.textContent]);
		}
		render() {
			return h("p", null, this.state.rows);
		}
	}
	root.render(h(List, { rows: "one" }));
	assert.deepEqual(heard, []);
	root.render(h(List, { rows: "two" }));
	assert.deepEqual(heard, [["one", "one", ["one", "one", "one"], "two"]]);
});

test("a mistake in working out the state is caught by the frame around the class", t => {
	const caught = [],
		{ R, h, root, box } = setup(t, { onCaughtError: error => caught.push(error.message) });
	class Broken extends R.Component {
		static getDerivedStateFromProps() {
			throw new Error("made-up mistake");
		}
		render() {
			return h("p", null, "never");
		}
	}
	class Frame extends R.Component {
		static getDerivedStateFromError() {
			return { broken: true };
		}
		render() {
			return this.state.broken ? h("b", null, "without the chart") : this.props.children;
		}
	}
	root.render(h(Frame, null, h(Broken)));
	assert.equal(box.textContent, "without the chart");
	assert.deepEqual(caught, ["made-up mistake"]);
});

test("a frame works out its words again after a mistake inside it", t => {
	const { R, h, root, box } = setup(t, { onCaughtError() {} });
	class Frame extends R.Component {
		constructor(props) {
			super(props);
			this.state = { error: null };
		}
		static getDerivedStateFromError(error) {
			return { error: error.message };
		}
		static getDerivedStateFromProps(props, state) {
			return { words: state.error ? "broken: " + state.error : "fine" };
		}
		render() {
			return this.state.error ? h("b", null, this.state.words) : this.props.children;
		}
	}
	const Bad = () => {
		throw new Error("made-up");
	};
	root.render(h(Frame, null, h(Bad)));
	assert.equal(box.textContent, "broken: made-up");
});
