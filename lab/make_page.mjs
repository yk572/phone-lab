// Builds docs/index.html and docs/event.ics. The data link is made the same way the page under test makes it.
import { writeFileSync } from "node:fs";
const lines = [
  "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Phone Lab//Test//EN", "BEGIN:VEVENT",
  "UID:test-1@phone-lab.example", "DTSTAMP:20261130T050000Z", "DTSTART:20261209T160000Z",
  "DTEND:20261209T163000Z", "SUMMARY:Test drop-off",
  "LOCATION:123 Test Street\, Springfield", "DESCRIPTION:Questions? Call or text 555-0100.", "END:VEVENT", "END:VCALENDAR",
];
const ics = lines.join("\r\n");
const data = "data:text/calendar;charset=utf-8," + encodeURIComponent(ics);
const google = "https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + encodeURIComponent("Test drop-off") +
  "&dates=20261209T160000Z/20261209T163000Z&location=" + encodeURIComponent("123 Test Street, Springfield");
const a = (label, href, download) => `<p><a class="b" ${download ? `download="test-drop-off.ics" ` : ""}href="${href}">${label}</a></p>`;
const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Calendar link test</title>
<style>body{font:17px system-ui;margin:20px}.b{display:block;padding:16px;margin:10px 0;background:#eee;border-radius:10px;color:#000;text-decoration:none;font-weight:600}</style>
</head><body>
<h1>Calendar link test</h1>
${a("Link A data download", data, true)}
${a("Link B data plain", data, false)}
${a("Link C address plain", "event.ics", false)}
${a("Link D address download", "event.ics", true)}
${a("Link E Google", google, false)}
</body></html>
`;
writeFileSync("docs/index.html", html);
writeFileSync("docs/event.ics", ics + "\r\n");
