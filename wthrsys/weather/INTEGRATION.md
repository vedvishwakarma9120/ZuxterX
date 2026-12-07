# Integrate the weather layer

Copy weather.css, forest.png, snow.svg and rain.svg together and load the stylesheet. Open preview.html locally for a standalone example. The target container needs a height from its content or layout. Give it position: relative (or keep its existing positioned layout) and isolation: isolate. Place the decorative layer inside it with z-index: -1 so the effects sit above the container background and behind its content. Opaque children cover the effect.

```html
<div class="wthrsys-layer" data-weather="summer" aria-hidden="true"></div>
```

Set the attribute in markup or update the mounted layer from code:

```js
const layer = document.querySelector(".wthrsys-layer");
layer.dataset.weather = "rain"; // "summer" | "winter" | "rain"
```

In React, render the same div with className="wthrsys-layer" and data-weather={weather}. Changes to the prop update the scene directly.

## Prompt for the next project

> Attached weather folder se weather.css, forest.png, snow.svg aur rain.svg mere project mein integrate karo. Project ka framework aur layout dekhkar main UI ke suitable visible background container mein ek aria-hidden weather layer lagao. Host ki existing positioning preserve karo, layer ko content ke peeche rakho aur asset path build mein verify karo. Ek code setting se summer, winter aur rain switch hon, default summer rakho. Koi admin panel ya visible switch mat banana. Teeno modes, mobile layout, reduced motion aur existing buttons ki clickability check karo. End mein setting ki exact file aur line batao.

