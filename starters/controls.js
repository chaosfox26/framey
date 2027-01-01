// Every ready-made control, each with the lines
// that make it: the very lines that run.
const KINDS = {
  "A button": (box, api) => {
    box.append(api.ui.button({
      label: "Press me",
      primary: true,
      onclick: () => box.append("Hi! "),
    }));
  },
  "A switch": (box, api) => {
    box.append(api.ui.toggle({
      label: "Light",
      note: "In every room",
      onchange: (on) => api.log("light", on),
    }));
  },
  "A slider": (box, api) => {
    box.append(api.ui.slider({
      label: "Volume",
      value: 30,
      onchange: (value) => api.log(value),
    }));
  },
  "A slider with more": (box, api) => {
    box.append(api.ui.slider({
      label: "Volume",
      value: 30,
      marks: [
        { value: 0, label: "Quiet" },
        { value: 100, label: "Loud" },
      ],
      reset: 50, // The arrow goes back to it.
      exact: true, // Press the number to type.
    }));
  },
  "A row": (box, api) => {
    box.append(api.ui.row({
      label: "Night Clock",
      note: "Runs",
      icon: "clock",
      end: api.ui.button({ label: "Stop" }),
    }));
  },
  "A row to press": (box, api) => {
    const row = api.ui.row({
      label: "Covers",
      end: "9 pictures",
      onclick: () => {
        row.end = "10 pictures";
      },
    });
    box.append(row);
  },
  "A part with a title": (box, api) => {
    box.append(api.ui.part({
      label: "Sound",
      note: "For all games",
      render: (part) => part.append(
        api.ui.toggle({ label: "Mute" }),
      ),
    }));
  },
  "A list": (box, api) => {
    box.append(api.ui.list({
      items: [{ label: "Blue" }, { label: "Pink" }],
      onselect: (name) => api.log(name),
    }));
  },
  "One of many": (box, api) => {
    box.append(api.ui.dropdown({
      label: "Size",
      items: ["Small", "Large"],
      value: "Small",
    }));
  },
  "A text field": (box, api) => {
    box.append(api.ui.text({
      label: "Your name",
      max: 40,
      onchange: (name) => api.log(name),
    }));
  },
  "A check box": (box, api) => {
    box.append(api.ui.check({
      label: "I have read it",
      onchange: (yes) => api.log(yes),
    }));
  },
  "A colour": (box, api) => {
    box.append(api.ui.color({
      label: "Light",
      value: "#5585ff",
    }));
  },
  "An order": (box, api) => {
    box.append(api.ui.order({
      label: "Tiles",
      items: ["Clock", "Music"],
      onchange: (ids) => api.log(ids),
    }));
  },
  "Tabs": (box, api) => {
    box.append(api.ui.tabs({
      items: [
        {
          label: "Sound",
          render: (part) => part.append("La la"),
        },
        {
          label: "About",
          render: (part) => part.append("By me"),
        },
      ],
    }));
  },
  "A list at the side": (box, api) => {
    box.append(api.ui.sections({
      items: [
        {
          label: "Sound",
          render: (part) => part.append("La la"),
        },
        {
          label: "About",
          render: (part) => part.append("By me"),
        },
      ],
    }));
  },
  "A picture": (box, api) => {
    box.append(api.ui.picture({
      label: "A red ball",
      // Or the address of a picture of yours.
      src: "data:image/svg+xml,"
        + "<svg xmlns='http://www.w3.org/2000/svg' "
        + "viewBox='0 0 9 9'>"
        + "<circle cx='4.5' cy='4.5' "
        + "r='4' fill='red'/></svg>",
      height: 100,
    }));
  },
  "Pictures": (box, api) => {
    // Yours have an address each.
    const ball = (color) => "data:image/svg+xml,"
      + "<svg xmlns='http://www.w3.org/2000/svg' "
      + "viewBox='0 0 9 9'>"
      + "<circle cx='4.5' cy='4.5' "
      + `r='4' fill='${color}'/></svg>`;
    box.append(api.ui.pictures({
      items: ["red", "gold", "teal", "navy"]
        .map((id) => ({
          label: id,
          src: ball(id),
        })),
      height: 64,
      onselect: (name) => api.log(name),
    }));
  },
  "Much to read": (box, api) => {
    box.append(api.ui.scroll({
      label: "News",
      height: 100,
      text: "Every line is news.\n".repeat(20),
    }));
  },
  "A long name": (box, api) => {
    box.append(api.ui.ticker({
      label: "This name moves when you point at it,"
        + " because it is too long for its place",
    }));
  },
  "What buttons do": (box, api) => {
    box.append(api.ui.hints({
      items: [{
        button: "x",
        key: "Delete",
        label: "Remove",
        onpress: () => box.append("Gone! "),
      }],
    }));
  },
  "A question": (box, api) => {
    box.append(api.ui.button({
      label: "Ask me",
      onclick: async () => {
        const yes = await api.ui.ask({
          title: "Do you like it?",
        });
        box.append(yes ? "Yes! " : "No. ");
      },
    }));
  },
  "A menu": (box, api) => {
    box.append(api.ui.button({
      label: "More",
      onclick: async () => {
        const id = await api.ui.menu({
          title: "This list",
          items: [
            { label: "Sort", items: ["By name"] },
            "Rename",
          ],
        });
        if (id) box.append(id + ". ");
      },
    }));
  },
  "A screen on top": (box, api) => {
    box.append(api.ui.button({
      label: "New alarm",
      onclick: async () => {
        const time = await api.ui.screen({
          title: "New alarm",
          render: (inside, close) => inside.append(
            api.ui.button({
              label: "At seven",
              onclick: () => close("7:00"),
            }),
          ),
        });
        if (time) box.append(time + ". ");
      },
    }));
  },
  "A number to read": (box, api) => {
    box.append(api.ui.value({
      label: "Battery",
      value: "80%",
    }));
  },
  "How far it is": (box, api) => {
    box.append(api.ui.progress({
      label: "Copying",
      value: 40,
      note: "40 of 100",
    }));
  },
  "Still working": (box, api) => {
    box.append(api.ui.spinner({ label: "Wait" }));
  },
  "Side by side": (box, api) => {
    const yes = api.ui.button({ label: "Yes" });
    const no = api.ui.button({ label: "No" });
    box.append(api.ui.group(yes, no));
    api.ui.focus(no); // It has the ring now.
  },
};

// The lines between the first and the last one.
const linesOf = (make) => String(make).split("\n")
  .slice(1, -1).map((line) => line.slice(4))
  .join("\n");

const api = Framey.register({
  render(box) {
    box.append(api.ui.button({
      label: "Show me every control",
      onclick: () => api.pages.open("controls"),
    }));
  },
});

api.pages.register({
  id: "controls",
  title: "Every control",
  mode: "full",
  render(box) {
    const names = Object.keys(KINDS);
    const live = Framey.el("margin: 12px 0");
    const code = Framey.el("");
    const show = (name) => {
      choice.value = name;
      live.replaceChildren();
      KINDS[name](live, api);
      code.replaceChildren(api.ui.scroll({
        label: "The lines that make it",
        height: 180,
        render: (part) => part.append(Framey.el(
          "font: 15px/20px monospace;"
            + "white-space: pre-wrap",
          linesOf(KINDS[name]),
        )),
      }));
      said.textContent = "";
    };
    const said = Framey.el("align-self: center");
    said.setAttribute("role", "status");
    const take = async (make) => {
      const lines = linesOf(make);
      try {
        await navigator.clipboard.writeText(lines);
        said.textContent = "Copied";
      } catch {
        said.textContent = "Copying did not work";
      }
    };
    const go = (by) => {
      const at = names.indexOf(choice.value) + by;
      show(names.at(at % names.length));
    };
    const choice = api.ui.dropdown({
      label: "Control",
      items: names,
      value: names[0],
      onchange: show,
    });
    choice.style.margin = "12px 0";
    box.append(choice, api.ui.group(
      api.ui.button({
        label: "Copy",
        onclick: () => take(KINDS[choice.value]),
      }),
      api.ui.button({
        label: "Before",
        onclick: () => go(-1),
      }),
      api.ui.button({
        label: "Next",
        onclick: () => go(1),
      }),
      said,
    ), live, code);
    show(names[0]);
  },
});
