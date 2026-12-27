/* Puts three texts together from what somebody types. Nothing is stored and nothing is sent: this file makes no request at all. */
{
  const at = id => document.getElementById(id), fields = ["title", "text", "example", "owner", "start", "until"];
  const VAGUE = /\b(usually|normally|generally|typically|mostly|sometimes|often|soon|promptly|timely|reasonable|appropriate|if possible|if necessary|where necessary|as needed|in most cases|and so on|etc)\b/gi;
  const long = day => new Date(day + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const read = () => Object.fromEntries(fields.map(f => [f, at(f).value.replace(/\r/g, "").trim()]));
  const oneLine = s => s.replace(/\s+/g, " ").replace(/\|/g, "/");
  const quote = s => s.split("\n").map(x => ("> " + x).trim()).join("\n");
  const held = v => v.start && v.until ? `From ${long(v.start)} to ${long(v.until)}.` : v.start ? `From ${long(v.start)}, without an end.` : v.until ? `Until ${long(v.until)}.` : "Without an end.";

  const message = v => [`Does our program follow this rule?`, "", v.title || "...", held(v), "", quote(v.text || "..."), ...(v.example ? [">", quote("Example: " + v.example)] : []), "",
    ...(v.owner ? [`${oneLine(v.owner)} decides this.`, ""] : []), "Please tell me:", "1. Where does the program do this? Is there more than one place?", "2. Does it do exactly this, also in the example?",
    v.until ? `3. What happens on the day after ${long(v.until)}? Who will change it?` : "3. If I change the rule one day, how do you find every place?", "", "Written with https://isaac-rnd.github.io/standingrule/write.html"].join("\n");

  const page = v => [`# RULE-1: ${oneLine(v.title) || "..."}`, "", [v.owner && `Owner: ${oneLine(v.owner)}`, v.start && `In effect from: ${v.start}`, v.until && `Until: ${v.until}`].filter(Boolean).join(" | "), "", v.text || "...",
    ...(v.example ? ["", `Example: ${v.example}`] : [])].join("\n").replace(/\n{3,}/g, "\n\n") + "\n";

  const hints = v => {
    const out = [], words = [...new Set((v.text + " " + v.example).match(VAGUE) || [])];
    if (words.length) out.push(`“${words.join("”, “")}”: a program can't guess what that means. What holds in the other cases?`);
    if (v.text && !/\d/.test(v.text + v.example)) out.push("There is no number in it. Is there an amount, a day or a limit?");
    else if (v.text && !/\d/.test(v.example)) out.push("An example with numbers shows most quickly whether everybody means the same.");
    if (v.start && v.until && v.until < v.start) out.push("The last day is before the first one.");
    return out;
  };

  // RFC 5545: commas, semicolons and line ends are escaped, and no line has more than 75 bytes
  const calendar = v => {
    const esc = s => s.replace(/[\\;,]/g, "\\$&").replace(/\n/g, "\\n"), day = s => s.replace(/-/g, "");
    const next = new Date(v.until + "T12:00:00Z"); next.setUTCDate(next.getUTCDate() + 1);
    const fold = line => { let out = "", size = 0; for (const c of line) { const n = new TextEncoder().encode(c).length; if (size + n > 74) { out += "\r\n "; size = 1; } out += c; size += n; } return out; };
    const alarm = (when, text) => ["BEGIN:VALARM", "ACTION:DISPLAY", `TRIGGER:${when}`, `DESCRIPTION:${esc(text)}`, "END:VALARM"];
    const name = `Last day of the rule: ${oneLine(v.title) || "..."}`;
    return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Standing Rule//write//EN", "BEGIN:VEVENT", `UID:${Date.now()}-${Math.random().toString(36).slice(2)}@standingrule.invalid`,
      `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, "")}`, `DTSTART;VALUE=DATE:${day(v.until)}`, `DTEND;VALUE=DATE:${day(next.toISOString().slice(0, 10))}`, `SUMMARY:${esc(name)}`,
      `DESCRIPTION:${esc(`${v.text}\n\nTomorrow the program should not do this any more. Has somebody changed it?`)}`, "TRANSP:TRANSPARENT", ...alarm("-P30D", name + ", in 30 days"), ...alarm("PT9H", name), "END:VEVENT", "END:VCALENDAR", ""].map(fold).join("\r\n");
  };

  let made = "";
  if (!at("until").value) { const d = new Date(); at("until").value = new Date(Date.UTC(d.getFullYear(), d.getMonth() + 4, 0)).toISOString().slice(0, 10); }      // the example ends in about three months
  const show = () => {
    const v = read(), text = message(v);
    at("message").textContent = text; at("page").textContent = page(v);
    at("mail").href = `mailto:?subject=${encodeURIComponent("A rule our program should follow: " + (oneLine(v.title) || "..."))}&body=${encodeURIComponent(text.replace(/\n/g, "\r\n"))}`;
    at("hints").replaceChildren(...hints(v).map(x => Object.assign(document.createElement("p"), { textContent: x })));
    at("calendar").hidden = !v.until;
    at("calendar-says").textContent = v.until ? `Your calendar will remind you 30 days before ${long(v.until)} and on that morning.` : "This rule has no last day. If you know one, enter it: rules that end are the ones that everybody forgets.";
    if (made) URL.revokeObjectURL(made);
    made = v.until ? URL.createObjectURL(new Blob([calendar(v)], { type: "text/calendar" })) : "";
    if (made) at("calendar").href = made;
  };
  at("write").addEventListener("input", show);
  at("write").querySelector("form").addEventListener("submit", e => e.preventDefault());
  at("empty").addEventListener("click", () => { for (const f of fields) at(f).value = ""; at("empty").parentElement.hidden = true; show(); at("title").focus(); });
  show();
}
