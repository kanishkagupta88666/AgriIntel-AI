# Commercial product design system

## Evidence and boundaries

Reviewed 2026-12-15. The [Connect public entry](https://www.agcoconnect.com/) linked [styles.cfd90a758004ee899ebb.css](https://www.agcoconnect.com/ui/styles.cfd90a758004ee899ebb.css?3f3f952e2153266ec513) and public app and vendor scripts. Chromium rejected the proxy certificate. Fetched the public files over verified HTTPS with curl and applied the stylesheet locally in Playwright to isolated representative elements, blocking further requests. Measurements below are CSS and computed probe results at 1440 × 900, not a logged-in session. No protected assets or code are redistributed.

Primary visual evidence came from the [dealer page](https://get.agcoconnect.com/for-dealers/), [dealer service dashboard](https://get.agcoconnect.com/assets/files/2018/12/AGCO-Connect-SC-service-dashboard.png), [dealer guide](https://get.agcoconnect.com/support/guide-for-dealers/), [worklist instructions](https://get.agcoconnect.com/support/guide-for-dealers/how-to-2/), [fleet overview](https://get.agcoconnect.com/support/my-fleet/), [alarm training](https://get.agcoconnect.com/support/how-to/) and [release material](https://get.agcoconnect.com/for-machine-owners/whats-new/). The [Connect introduction](https://get.agcoconnect.com/) links [a demonstration](https://youtube.com/watch?v=vNjYnhPiwZo). Video frames were not used. [Corporate site](https://www.agcocorp.com/) and [logo resources](https://news.agcocorp.com/agco-corp-logos) provide identity context only. No authorization inferred.

The public guide uses WordPress. Connect itself ships scoped component CSS, Bootstrap-style rules, Webpack, React/React DOM and Google Maps references. Highcharts selectors and IcoMoon and Font Awesome 5 faces are present. These references do not establish the active library for each screen. Private routes, transitions, loader timing, live mobile breakpoints, current map provider, exact chart series, table skin and authenticated overrides remain unverified. The public entry declares a 572px viewport. We keep Streamlit, DuckDB and Plotly.

| Probe or selector | Observed property |
|---|---|
| Body | Roboto, -apple-system, BlinkMacSystemFont, Segoe UI, Helvetica Neue, Arial, sans-serif with system emoji fallbacks. 400, 14.4/21.6px, normal spacing |
| Heading | h1 500 36/43.2px, h2 500 28.8/34.56px. Header brand Roboto Condensed 400 27.2/27.2px |
| Sidebar | Sticky offset 64px, link 500 16/38px, 12px padding, 1px separators, 64px computed height, 16px icon |
| Dashboard | 133px minimum module height, 12px bottom margin. Performance KPI example 80% wrapper, 200% value yielding 23.04/34.56px, 400, 10px radius |
| Controls | Button 14.4/21.6px with 6 × 12px padding and 1px radius. Probe table heading 16px bold, 12px padding, 2px bottom rule. Sticky header shadow 4px 0 4px black at 75% |
| Palette | Primary #AE132A (174,19,42), hover #8C0F22 (140,15,34), charcoal selected #272727 (39,39,39), context controls #000000 (0,0,0), ink #121212 (18,18,18), body #474747 (71,71,71) |
| Surfaces | Canvas #F3F3F3 (243,243,243), fleet header #FFFFFF (255,255,255), modules and sidebar #E5E5E5 (229,229,229), hover #EDEDED (237,237,237), table border #DBDBDB (219,219,219), rail line #BFBFBF (191,191,191) |
| Alerts | Warning #ECDACC (236,218,204) on #522300 (82,35,0) ink, danger #EFD0D4 (239,208,212) with #5A0A16 (90,10,22), success #D4E0CF (212,224,207) with #143509 (20,53,9) |

## Side-by-side assessment

Compared the 1200 × 800 dealer reference with the running application and earlier captures 01, 02, 03, 07, 08 and 09. The reference artwork embeds a roughly 1110px screen with a 44px masthead, 180px navigation and two compact overview panels above a large map. These are image estimates, not CSS dimensions. Sampled header approximately #2A2A2A (42,42,42). Fleet training shows a left entity list and central map. Alarm training shows narrow status columns, alternating rows and red selections. Older imagery may differ from current deployments.

AgriIntel previously used Source Sans, a 300px filter rail, a tall white title area, radio pills, card shadows and a large unavailable tile above the trend. Small screens wrapped navigation. Preserve useful dealer handoff, units and audit trails. Compress the top stack, anchor navigation in charcoal, group labelled controls, surface observed priorities first and move details behind disclosure. Use a territory matrix in the spatial panel because the service provides identifiers without coordinates. Never infer boundaries or plot fabricated locations.

## Implementation

- `ui/tokens.py` holds color and size tokens, font embedding and CSS variables. `ui/fonts/` contains Latin Roboto and Roboto Condensed, upstream @fontsource-variable 5.3.1 releases verified against npm SHA-512 integrity values, with both OFL notices. No external font requests. The local fallback is Arial and then sans-serif. Native Streamlit configuration mirrors the palette before the stylesheet loads.
- `ui/product.css` sets 12px spacing, 2px radius, 18px icon size, a subtle 0 1px 3px shadow and a 248px desktop filter rail. The dark masthead has a 56px minimum, white controls and a selected underline. We kept the three keyboard-operable workspace choices across the top to leave the rail for filters. Header type is 27.2px condensed on desktop. KPI values are 24px/29.76px at weight 500 with tabular numbers. Three columns at 1024px and two at 390px avoid truncation. Form controls keep native semantics. Cards use borders and text status. Operational screens retain named actions and append-only audit history.
- `ui/theme.py` applies shared Plotly defaults in the app and HTML exports. Observations use charcoal, plans dotted red, forecasts explicitly labelled and dashed, uncertainty shown at its original horizon. A dealer forecast compares the prior complete window with next-window target and point estimate. No monthly values are interpolated. Signed SHAP excludes base and margin rows. The shortfall waterfall is an arithmetic reconciliation only. The inventory scatter adds dealer and family on hover. Sampled dealer activity markers in official artwork are approximately blue #427CC1 (66,124,193) and green #73B839 (115,184,57). We use darker supporting colors #236893 and #266611 for contrast. Map marker colors are not evidence of the private chart palette.
- No logo is bundled. Only where rights have been confirmed, point AGRIINTEL_AUTHORIZED_LOGO to an approved local PNG or JPEG and set AGRIINTEL_LOGO_PLACEMENT to header, sidebar or off. The supplied file is rendered proportionally. Keep independent disclosure and avoid logo placement inconsistent with the permission.
- C7 remains a completed InvestigationResult. A compatible provider may explicitly declare an on_progress keyword for sanitized text updates. The existing three-argument provider receives no additional parameter. No inferred tool trace or generated interim response. Session recall restores a question for review without repeating an operation.
- Health uses active pointer IDs and matching manifests. Dataset version is generator_version. Structural checks, stale cutoff, missing public manifests and commercial model approval have separate labels. Approval cannot be inferred from a file or a structural pass.

## Browser evidence

The following are Chromium captures of an isolated invented test warehouse. Baseline 62badf9 was captured before modifying the interface. No production data or private AGCO screenshots are included.

| Viewport | Original | Refined |
|---|---|---|
| 1920 × 1080 | [Before](screenshots/design/before/1920.png) | [After](screenshots/design/after/1920.png) |
| 1440 × 900 | [Before](screenshots/design/before/1440.png) | [After](screenshots/design/after/1440.png) |
| 1280 × 800 | [Before](screenshots/design/before/1280.png) | [After](screenshots/design/after/1280.png) |
| 1024 × 768 | [Before](screenshots/design/before/1024.png) | [After](screenshots/design/after/1024.png) |
| 390 × 844 | [Before](screenshots/design/before/390.png) | [After](screenshots/design/after/390.png) |

[Phone chart](screenshots/design/after/mobile_chart.png) · [Phone Copilot](screenshots/design/after/mobile_copilot.png) · [Investigation](screenshots/design/after/02_copilot_answer_fixture.png) · [Decision](screenshots/design/after/03_decision_saved_fixture.png) · [Provenance](screenshots/design/after/09_provenance_fixture.png)

### Accessibility and limitations

Playwright checks both loaded fonts, masthead color, visible hit targets, keyboard switching with ArrowRight, page overflow and table containment. The phone grid measured 1127px of internal content in a 330px scroller. The initial 23px phone radio hit box grew to 48px. The 1024px KPI layout originally clipped wholesale and orphaned a count. The revised grid uses two equal rows. Plotly keeps underlying data tables. Mode and approval status use words alongside color.

Computed relative-luminance contrast ratios are 7.18 to 1 for white on brand red, 14.94 to 1 for white on charcoal, 8.37 to 1 for body text on canvas and 7.31 to 1 for blue focus on white. These are sampled checks, not a full WCAG audit. Screen-reader use, native mobile browsers, authorized logo variants, actual service latency and current private Connect styling remain unverified.
