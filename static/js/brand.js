import { APP_NAME, TAGLINE } from "../config.js";

const name = APP_NAME.toLowerCase();
const wordmark = document.querySelector(".wordmark");
const label = document.createElement("span");
label.className = "sr-only";
label.textContent = name;

const artwork = document.createElement("span");
artwork.className = "wordmark-art";
artwork.setAttribute("aria-hidden", "true");
artwork.innerHTML = `
  <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" focusable="false">
    <path d="M 19.5 9.25 A 8 8 0 1 0 19.5 14.75"
          stroke="currentColor" stroke-width="3.5" stroke-linecap="round"/>
  </svg>`;
artwork.append(name.slice(1));
wordmark.append(label, artwork);

const tagline = document.querySelector(".tagline");
if (tagline) tagline.textContent = TAGLINE;
document.title = tagline ? APP_NAME : `${APP_NAME} | ${document.title}`;
