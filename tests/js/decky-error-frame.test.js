"use strict";
// React's error frames: a plugin that catches its own drawing mistakes keeps the rest of its page.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { RENDERERS, withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

/* Two frames as plugins write them, and a part that breaks when it is told to. */
const FRAMES = `
	window.caught=[];
	class Frame extends R.Component{
		constructor(props){super(props);this.state={hasError:false}}
		static getDerivedStateFromError(error){return {hasError:true,message:error.message}}
		componentDidCatch(error,info){window.caught.push([this.props.name||"",error.message,typeof info.componentStack])}
		render(){return this.state.hasError?h("p",null,"Caught: "+this.state.message,
			h("button",{onClick:()=>this.setState({hasError:false})},"Again")):this.props.children}
	}
	const Bad=({when=true,say="broken"})=>{if(when)throw new Error(say);return h("i",null,"fine")};
`;
const caught = e => JSON.parse(JSON.stringify(e.realm.caught));
const fine = e => {
	assert.equal(e.host.status().panel, "mounted");
	assert.deepEqual(e.failures, []);
};

withBoth(test, "a part that breaks at once is replaced, and what is beside it stays", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`h("div",null,h("b",null,"before "),h(Frame,null,h("section",null,h(Bad))),h("b",null," after"))`, FRAMES),
	);
	assert.equal(e.text(), "before Caught: brokenAgain after");
	assert.equal(e.find("section"), null);
	assert.deepEqual(caught(e), [["", "broken", "string"]]);
	fine(e);
});

withBoth(test, "a part that breaks later is replaced, cleaned up, and can be tried again", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [bad,set]=R.useState(false);window.set=set;return h("div",null,h("input",null),h(Frame,null,h(Timer),h(Bad,{when:bad})))`,
			FRAMES +
				`window.running=0;const Timer=()=>{R.useEffect(()=>{window.running++;return ()=>{window.running--}},[]);return "ticking "};`,
		),
	);
	const input = e.find("input");
	assert.equal(e.text(), "ticking fine");
	assert.equal(e.realm.running, 1);
	e.act(() => e.realm.set(true));
	assert.equal(e.text(), "Caught: brokenAgain");
	assert.equal(e.realm.running, 0, "The part beside the broken one is ended as well");
	assert.equal(e.find("input"), input, "The rest of the page is not drawn anew");
	e.act(() => e.realm.set(false));
	assert.equal(e.text(), "Caught: brokenAgain");
	e.click(e.find("button"));
	assert.equal(e.text(), "ticking fine");
	assert.equal(e.realm.running, 1);
	fine(e);
});

for (const kind of ["useEffect", "useLayoutEffect"])
	withBoth(test, `a mistake in ${kind} is caught too`, async (t, create) => {
		const e = await openPlugin(
			t,
			create,
			panel(
				`h("div",null,"before ",h(Frame,null,h(Late)))`,
				FRAMES + `const Late=()=>{R.${kind}(()=>{throw new Error("late")},[]);return "drawn"};`,
			),
		);
		assert.equal(e.text(), "before Caught: lateAgain");
		assert.deepEqual(caught(e), [["", "late", "string"]]);
		fine(e);
	});

withBoth(test, "a mistake while cleaning up is caught too", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [on,set]=R.useState(true);window.set=set;return h(Frame,null,"kept ",on&&h(Rude))`,
			FRAMES + `const Rude=()=>{R.useEffect(()=>()=>{throw new Error("rude")},[]);return "here"};`,
		),
	);
	assert.equal(e.text(), "kept here");
	e.act(() => e.realm.set(false));
	assert.equal(e.text(), "Caught: rudeAgain");
	fine(e);
});

withBoth(test, "the innermost frame catches, and one that fails itself hands on to the next", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h("div",null,h(Frame,{name:"outer"},"kept ",h(Frame,{name:"inner"},h(Bad))),
				h(Frame,{name:"next"},"lost",h(Hopeless,null,h(Bad,{say:"first"}))))`,
			FRAMES +
				`class Hopeless extends R.Component{state={bad:false};static getDerivedStateFromError(){return {bad:true}}
				render(){if(this.state.bad)throw new Error("second");return this.props.children}};`,
		),
	);
	assert.equal(e.text(), "kept Caught: brokenAgainCaught: secondAgain");
	assert.deepEqual(caught(e), [
		["inner", "broken", "string"],
		["next", "second", "string"],
	]);
	fine(e);
});

withBoth(test, "a frame that only has componentDidCatch may set its state there", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h("div",null,"before ",h(Old,null,h(Bad)))`,
			FRAMES +
				`class Old extends R.Component{state={why:""};componentDidCatch(error){this.setState({why:error.message})}
				render(){return this.state.why?"Old: "+this.state.why:this.props.children}};`,
		),
	);
	assert.equal(e.text(), "before Old: broken");
	fine(e);
});

/* Says when it begins and ends, as a class and as a function. */
const WATCHERS = `
	window.log=[];const say=word=>window.log.push(word);
	class Kid extends R.Component{componentDidMount(){say("class begins")}
		componentWillUnmount(){say("class ends")} render(){return "class "}}
	const Hook=()=>{R.useLayoutEffect(()=>{say("layout begins");return ()=>say("layout ends")},[]);
		R.useEffect(()=>{say("effect begins");return ()=>say("effect ends")},[]);return "hook "};
	const mark=name=>node=>say(name+(node?" set":" cleared"));
`;
const log = e => [...e.realm.log];

withBoth(test, "what stands beside a part that breaks at once never began, so it is not ended", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [bad,set]=R.useState(true);const [ref]=R.useState(()=>mark("p")),[own]=R.useState(()=>mark("kid"));window.set=set;
				return h(Frame,null,h("p",{ref}),h(Kid,{ref:own}),h("div",null,h(Hook)),h(Bad,{when:bad}))`,
			FRAMES + WATCHERS,
		),
	);
	assert.equal(e.text(), "Caught: brokenAgain");
	assert.deepEqual(log(e), []);
	e.act(() => e.realm.set(false));
	e.click(e.find("button"));
	assert.equal(e.text(), "class hook fine");
	const began = ["class begins", "effect begins", "kid set", "layout begins", "p set"];
	assert.deepEqual(log(e).sort(), began);
	e.act(() => e.realm.set(true));
	assert.equal(e.text(), "Caught: brokenAgain");
	assert.deepEqual(
		log(e).slice(began.length).sort(),
		["class ends", "effect ends", "kid cleared", "layout ends", "p cleared"],
		"What did begin is ended, once",
	);
	fine(e);
});

withBoth(test, "a ref that was never given its element is not cleared", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [n,set]=R.useState(1);window.set=set;return h(Frame,null,h("p",{ref:mark("ref "+n)}),h(Bad,{when:n>1}))`,
			FRAMES + WATCHERS,
		),
	);
	e.act(() => e.realm.set(2));
	assert.equal(e.text(), "Caught: brokenAgain");
	assert.deepEqual(log(e), ["ref 1 set", "ref 1 cleared"]);
	fine(e);
});

withBoth(test, "a mistake after the drawing is over once the part is tried again", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h(Frame,null,h(Once))`,
			FRAMES +
				`window.tries=0;const Once=()=>{R.useEffect(()=>{if(++window.tries===1)throw new Error("first try")},[]);return "drawn"};`,
		),
	);
	assert.equal(e.text(), "Caught: first tryAgain");
	e.click(e.find("button"));
	assert.equal(e.text(), "drawn");
	assert.equal(e.realm.tries, 2);
	assert.equal(caught(e).length, 1);
	fine(e);
});

// React has its own way to tell: this is about the list that Framey keeps for each plugin.
test("a mistake that a frame caught is noted in the plugin's status", async t => {
	const e = await openPlugin(t, RENDERERS["Framey's renderer"], panel(`h(Frame,null,h(Bad))`, FRAMES));
	assert.deepEqual(e.host.status().errors, ["broken"]);
	fine(e);
});

// Only with Framey's renderer: React's test helper keeps what nobody caught to itself.
test("a mistake outside every frame still ends the page", async t => {
	const e = await openPlugin(
		t,
		RENDERERS["Framey's renderer"],
		panel(
			`const [bad,set]=R.useState(false);window.set=set;return h("div",null,h(Frame,null,"kept"),h(Bad,{when:bad}))`,
			FRAMES,
		),
	);
	e.act(() => e.realm.set(true));
	assert.equal(e.host.status().panel, "failed");
	assert.deepEqual(e.failures.map(String), ["Error: broken"]);
});
