# Client memory: profiles that fill themselves

Product spec, 2026-12-05. Status: proposed, not built. Not a pivot: an addition that works with or without Ondra
answering customers (see Assist mode in `docs/ROADMAP.md`).

## Why

Every dealer's CRM is half empty, because salespeople don't type notes. Ondra already sees the conversations, so it can
keep the record instead: what each client wants, what they can spend, what they drive, what was promised, and who looks
after them, from every call, WhatsApp, text and email, with no typing.

Positioning: **Ondra is your dealership's memory.** Not a second CRM: Ondra fills in the client's profile and pushes it
into the CRM the dealer already uses.

What it sells, in the dealer's words:

1. **"I know this customer in ten seconds."** A brief before every call: last conversation, what they want, what was
   promised.
2. **"My customers stay mine when a salesperson leaves."** Every conversation is on the dealership's record, not in a
   salesperson's personal WhatsApp.
3. **"The right car finds the right buyer."** When a car arrives that matches what clients asked for, the right
   salesperson is told, with a drafted message to approve.
4. **"Nothing falls through the cracks."** Promises become tasks. Anyone waiting too long gets flagged.
5. **"I finally know why deals are lost."**

## The one job of the client profile

Let anyone on the team understand a client in ten seconds before they talk to them, and trust what they read.

Trust is the whole product. One wrong fact ("wants a Tahoe" when they said *not* a Tahoe) and staff stop reading. So:

- **Every fact shows its source.** Tap it and see the message, or the moment in the call, it came from.
- **Staff can correct anything in one tap.** A person's correction always wins. Ondra never overwrites a fact a person
  confirmed or entered; it can only suggest a change.
- **AI-made facts look AI-made.** Blue, with "From Ondra", per the design rules. Facts a person confirmed or typed look
  like normal text.

## What's built today, and the gaps

| Area | Today | Gap |
|---|---|---|
| Who they are | `contacts`: name (with a "heard on a call, check spelling" flag), language, preferred channel, tags, notes. `contact_identities`: numbers and emails messages actually came from. `contact_relations`: spouse, assistant. | Good. Add "best time to reach". |
| What they want | One `deals.vehicle_of_interest` JSON per deal, overwritten by each update. | **A wishlist:** several cars per client, each with its own details, status and source. |
| Money | `deals.budget_min/max`, `payment_method`, `timeline`. Trade-in loosely inside the JSON. | Trade-in as its own record: vehicle, miles, condition, payoff. Financing status. |
| Garage | `DmsAdapter.get_customer` and repair orders (mock and CSV). | **Cars they bought from you** and service history from the DMS. Cars they mention owning. |
| Promises | Tasks from Ondra's handoffs. | Commitments heard in any conversation ("I'll send photos tomorrow", "coming Saturday") become tasks with a due date. |
| Relationship | Who looks after them, last contact, one timeline across channels. | Good. |
| Outcome | `deals.lost_reason`, free text. | A fixed list of lost reasons, so they can be counted. |
| Sources | None. Facts carry no link to where they came from. | **Facts with sources.** |
| Whose conversations | Only Ondra's own conversations update the deal (`update_lead_fields`, during its replies). | **Extraction from staff conversations too**: the heart of Assist mode. |

## Design

### Facts with sources (new table: `client_facts`)

One row per thing known about a client.

- `tenant_id` (with row-level security, like every dealer table)
- `contact_id`
- `kind`: `wants_vehicle`, `budget`, `trade_in`, `owns_vehicle`, `bought_vehicle`, `timeline`, `payment`, `promise`,
  `preference`, `lost_reason`
- `value`: JSON, shaped by kind
- `source`: the message id, or the call id plus the second in the recording, or `dms`, `staff` or `import`
- `by`: `ai`, `staff`, `dms`
- `status`: `suggested`, `confirmed`, `rejected`, `superseded`
- `confidence`
- `superseded_by`
- timestamps

Profile sections are views over current facts. The existing deal columns stay and are kept in sync, so nothing that
reads them today breaks.

### The wishlist

Each `wants_vehicle` fact is a card with:

- make and model, or a body type ("a 3-row SUV");
- year range, colours, must-haves, deal-breakers;
- budget, when given for this car;
- status: still looking, bought here, bought elsewhere, dropped;
- **matching stock** from the inventory feed (built), with days on lot.

A client can have several cards ("Tahoe for him, something small for their daughter").

### Extraction from every conversation

- **When:** after a conversation goes quiet for about 10 minutes, or when a call ends. Not on every message.
- **What it reads:** the new messages or transcript, plus the client's current facts, so Ondra suggests changes rather
  than repeating itself.
- **What it returns:** new or changed facts, each with its exact source.
- **Model:** a small model, Haiku, is enough for extraction. Cost is tracked per dealership by the existing usage
  records (`ai_usage`, purpose `memory`).
- **Never extracted or stored**, and redacted from summaries: Social Security numbers, dates of birth, credit scores,
  bank or card numbers, driver's licence numbers. Dealers fall under the FTC Safeguards Rule, and Ondra has no reason
  to hold these.
- **Opt-outs:** extraction is internal. It sends nothing, so an opted-out client is still remembered. Every outbound
  rule stays as it is.
- **VIPs: proposed off.** The product rule says VIPs never get an AI reply, draft or voice answer, and the design rules
  say a VIP surface shows no AI summary. So by default Ondra does not curate VIP profiles. **Founder decision needed**,
  below.

### Promises become tasks

"I'll send you the Carfax tomorrow" from Daniel becomes a task for Daniel due tomorrow, linked to the message.
"I'll come by Saturday" from the client becomes a soft reminder on the deal, or an appointment if a time was agreed.

### The brief before a call

When a known client calls or messages, whoever picks it up sees three lines first:

- **Last conversation:** when, with whom, about what.
- **Wants:** the top wishlist card and budget.
- **Open promises:** what we owe them, and what they said they'd do.

The same three lines go into Ondra's VIP and handoff alerts, so the owner's phone shows them too.

### New-arrival matching

When the inventory feed adds a car, compare it with every open wishlist card. A match tells the client's salesperson
and drafts a personal message for them to approve. This is the roadmap's re-engagement item; nothing sends without a
person, and marketing consent rules still apply.

### Into the dealer's CRM

The ADF lead push (built) adds the wishlist, trade-in and a short summary in its comments field. That way the
salesperson's CRM is full without anyone typing.

### Cars bought and service history

Extend `DmsAdapter` with `get_sales(customer)` and `get_vehicles(customer)`. These start with CSV (`CsvDms`, built
pattern), because most small DMSs export but few have open APIs. Each sale becomes a `bought_vehicle` fact with source
`dms`. Service history comes from repair orders, already there.

## Screens

On the client profile in `apps/web`, from the top:

1. The three-line brief.
2. **Wants:** wishlist cards with matching stock.
3. **Money and trade-in.**
4. **Garage:** cars bought here, cars they own, service visits.
5. **Promises:** open, then done.
6. The timeline (built).

Each AI fact has its source link and one-tap confirm, edit or remove. A "Ondra learned 3 new things" note on the
profile shows recent suggestions for a person to glance at.

Build with the `ondra-ui` skill; run its review and `npm run review:ui`.

## Build order

Each step ends with tests passing and a demo on the seeded dealership.

1. **Facts with sources** (`client_facts`, row-level security, staff edits win) and **extraction from every
   conversation**, including staff's. Acceptance:
   - From a seeded WhatsApp chat between Daniel and a buyer, Ondra fills the wishlist, budget, trade-in and one
     promise, each linking to its message.
   - A staff correction is never overwritten.
   - No SSN-like or card-like number is stored.
   - Tested with conversation evals.
2. **The profile screen** and **the brief before a call.**
3. **Promises become tasks**, and **lost reasons** from a fixed list.
4. **ADF push carries the profile.**
5. **New-arrival matching.**
6. **DMS sales and vehicles** (CSV first).

Capture comes first in real life, because a profile can only fill from conversations Ondra sees:

- **WhatsApp:** coexistence (in progress).
- **Email:** forwarding (built).
- **Calls:** the dealer's number forwarded or ported to Ondra, with a recording notice.

Steps 1 to 4 work on seeded data before capture is live.

## Founder decisions needed

1. **VIP profiles:** keep Ondra out of them entirely (proposed), or allow facts only, never summaries or drafts?
2. **Recording calls:** a notice on every call, or only for dealers in two-party-consent states? This is a question for
   counsel.
3. **Retention:** how long to keep recordings and transcripts. Suggestion: recordings 90 days, transcripts and facts
   for as long as the client is active.
4. **The pilot's number:** suggestion: "every WhatsApp lead has a filled profile and is in DealerCenter within
   5 minutes, with no typing".

## Questions for the pilot dealer

- Do salespeople text or WhatsApp customers from their own phones? If so, which conversations would they move onto the
  dealership's number?
- What can DealerCenter export: customers, sales, service? As CSV, or through an API?
- Which three facts do they wish their CRM always had? Use their answer to order the profile sections.

## Out of scope for now

- Live suggestions during a call.
- Credit or financing applications.
- Mass marketing (see the roadmap).
- Replacing the dealer's CRM.
