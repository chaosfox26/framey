# Check-ins: moving a Decky-style plugin to Framey

An example for people who have written a Decky plugin and want to bring their own source to Framey. It counts finished practice, reading and planning sessions, and remembers the total.

This is a **hand-made port** of made-up code, not a converted Decky plugin. It shows how familiar calls map across. It does not make other Decky plugins run. For that, and its limits, see [Decky plugins](../../docs/decky.md).

## Run it

1. Copy this folder to `~/framey/plugins/decky-style` on the headset. Keep the name.
2. Open **Plugins > Session Check-ins**, press **Start**, then **Open**.
3. Choose **Practice**, **Read** or **Plan**, press **Save goal**, then **Check in**.

Only `plugin.json`, `main.js` and `backend.py` are used on the headset.

## What maps to what

| In a Decky plugin | Here |
|---|---|
| `call("save_goal", goal)` | The helper sends `api.call("save_goal", [goal])`. `backend.py` checks and unpacks the list. |
| `callable("check_in")()` | Gives back the backend's answer. An `{error}` becomes a rejected promise. |
| `addEventListener(name, fn)` | `api.events.on`. The backend sends a list, which becomes the function's arguments. |
| `removeEventListener(name, fn)` | Removes that exact function. |
| Saved settings | `fy.settings` in the backend. |
| `onDismount` | `api.cleanup`. |
| `definePlugin` and React controls | One `Framey.register({render})` with `api.ui` controls. |

The helper is [`compat/decky-source.js`](../../compat/decky-source.js). It covers calls and events only: no React, no Decky controls and no Steam Deck hardware.

## Change it

`main.js` is made from the helper plus `source.js`. Edit `source.js`, never `main.js`, then run from the repository's top folder:

```sh
python3 examples/decky-style/build.py
python3 -m unittest discover -s tests -p 'test_fy_decky_example.py'
```

Framey is not affiliated with Decky Loader. Please report problems with this example to [Framey](https://github.com/chaosfox26/framey/issues), and keep the licence and credits of any plugin you port.
