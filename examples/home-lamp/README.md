# Home Lamp

One lamp in the person's own network, and one button. It shows how a plugin asks for a device at home. There is no Python part and no build step.

1. The button says **Choose a lamp**. Pressing it opens Framey's own question, where the person picks the lamp and allows it.
2. Framey draws the page again. Now the button says **Turn it on or off**.
3. If the lamp cannot be reached, the page says so and shows both buttons: the lamp may be back a moment later, or the person chooses another one.

## Make it yours

- **The path is made up.** `/toggle` in `main.js` stands for what your lamp understands. Its maker's guide says which path and method that is, and whether it needs a password.
- **The words in the question** come from `label` and `why` in `plugin.json`. Change `port` and `scheme` there if your lamp needs others.
- **No address belongs in your code.** The person chooses the lamp, Framey keeps the address, and your page writes `home://lamp/`.
- Copy the folder, give the copy your plugin's id as its name, and put the same id in `plugin.json`.

It was tried with a made-up lamp in Framey's own tests, not with a real one.

Every call and every refusal is explained under [Devices at home](../../docs/plugins.md#devices-at-home).
