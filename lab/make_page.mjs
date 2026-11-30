// Builds the test pages and their calendar files. The data link is made the same way the page under test makes it.
// Three pages (index, p2, p3), each with its own made-up events, so a second try never meets an event already added.
import { writeFileSync } from "node:fs";

const ics = (tag) => [
  "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Phone Lab//Test//EN", "BEGIN:VEVENT",
  `UID:test-${tag.toLowerCase()}@phone-lab.example`, "DTSTAMP:20261130T050000Z", "DTSTART:20261209T160000Z",
  "DTEND:20261209T163000Z", `SUMMARY:Test drop-off ${tag}`,
  "LOCATION:123 Test Street\\, Springfield", "DESCRIPTION:Questions? Call or text 555-0100.", "END:VEVENT", "END:VCALENDAR",
].join("\r\n");
const data = (tag) => "data:text/calendar;charset=utf-8," + encodeURIComponent(ics(tag));
const google = (tag) => "https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + encodeURIComponent(`Test drop-off ${tag}`) +
  "&dates=20261209T160000Z/20261209T163000Z&location=" + encodeURIComponent("123 Test Street, Springfield");
const a = (label, href, download) => `<p><a class="b" ${download ? `download="${download}" ` : ""}href="${href}">${label}</a></p>`;

for (const set of [1, 2, 3]) {
  const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Calendar link test</title>
<style>body{font:17px system-ui;margin:20px}.b{display:block;padding:16px;margin:10px 0;background:#eee;border-radius:10px;color:#000;text-decoration:none;font-weight:600}</style>
</head><body>
<h1>Calendar link test ${set}</h1>
${a("Link A data download", data(`A${set}`), `test-drop-off-a${set}.ics`)}
${a("Link B data plain", data(`B${set}`), "")}
${a("Link C address plain", `event-c${set}.ics`, "")}
${a("Link D address download", `event-d${set}.ics`, `test-drop-off-d${set}.ics`)}
${a("Link E Google", google(`E${set}`), "")}
</body></html>
`;
  writeFileSync(set === 1 ? "docs/index.html" : `docs/p${set}.html`, html);
  writeFileSync(`docs/event-c${set}.ics`, ics(`C${set}`) + "\r\n");
  writeFileSync(`docs/event-d${set}.ics`, ics(`D${set}`) + "\r\n");
}
