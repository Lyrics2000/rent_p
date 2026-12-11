# Rentobay roadmap

Built in this order, one commit or more per phase on the `rentobay-v2` branch. Run the tests with
`docker compose run --rm backend python manage.py test`.

**Needs you** marks what only the owner of Rentobay can arrange, such as an account with a bank or Safaricom.
Those parts are built to run on settings in `.env`, with a test mode until the real account is there.

## 1. Fix before launch
- [x] Repair sign in, email confirmation and password reset
- [x] Remove pages that crashed or leaked data, and update Django
- [x] Commit the work
- [ ] Replace the leaked keys, and make the GitHub repository private (**needs you**)

## 2. Money
- [x] M-Pesa prompt for deposits, rent and land instalments (**needs you**: a live paybill, and advice on holding customer money)
- [x] Check every M-Pesa receipt, send receipts and rent reminders
- [x] Featured listings and monthly plans for agents and developers

## 3. Trust
- [x] Verify agents and owners with ID and a licence or title deed, and show a badge
- [x] Reviews of agents and properties, and a way to report scam listings
- [x] Warn people before they pay outside the site

## 4. Growth
- [x] Saved searches with alerts
- [x] A page for each county and neighbourhood, and WhatsApp sharing
- [x] Installable app, and Swahili for public and customer pages (**needs you**: a native speaker to read it; the workspace, emails and legal pages are still in English)

## 5. Operations
- [x] Dashboard with views, leads and conversions for each role
- [x] Live server with https, backups and error alerts, see `LIVE.md` (**needs you** for the server and domain)

## 6. Wow on the first visit
- [ ] AI search box (**needs you** for an AI key)
- [ ] 3D tours, video walkthroughs and drone footage on listings
- [ ] Full screen map: draw an area, live price pins, rent heatmap

## 7. Data nobody else has
- [ ] Price check badge against the area average
- [ ] Neighbourhood scores
- [ ] Land due diligence: title search, survey map, lease expiry

## 8. Pro tools
- [ ] Agent CRM with a pipeline, follow-ups and a leaderboard
- [ ] Off plan project pages with units, payment plans and progress photos
- [ ] Digital lease with signatures and condition reports

## 9. Effortless money
- [ ] Rent wallet
- [ ] Escrow for land deposits (**needs you** for a licensed partner)
- [ ] Diaspora buying: cards, USD prices, an agent who inspects (**needs you** for a card provider)

## 10. Polish
- [ ] Design system with animations, skeleton loaders and dark mode

## 11. Tenants and buyers
- [ ] Roommate matching, tenant credit profile, maintenance requests, move-in services
- [ ] Mortgage calculator, buying cost estimate, compare four properties, price history and price drop alerts

## 12. Land, landlords and agents
- [ ] Build cost estimate, terrain and distances, group buying
- [ ] Rent collection dashboard, suggested rent and vacancy, KRA report
- [ ] Lead alerts with response time, commission splits, AI listing writer

## 13. Community and business
- [ ] Reviews of landlords and buildings, area guides with questions, fraud shield
- [ ] Short stays, corporate housing, open API and widgets
