EU TED Public Procurement and Tenders Extractor

Extract live European Union and EEA public procurement tenders, RFPs, early planning notices, and contract award results directly from the official Tenders Electronic Daily (TED Europa) Search API v3. Covers all 27 EU member states plus EEA and Switzerland with flattened English-preferred titles and buyer names, buyer emails, CPV sector codes, estimated and awarded contract values, submission deadlines, winning supplier names and identifiers, and official HTML, PDF, and XML notice links. Built for European bid management teams, public-sector B2B sales intelligence, competitor win tracking, and AI procurement agents.

Key Features

1. Official Keyless TED Search API v3: Queries api.ted.europa.eu/v3/notices/search directly with zero API keys, zero login walls, zero proxy costs, and zero browser overhead.
2. Zero-Syntax Filtering + Expert Query Override: Filter effortlessly by notice category (competition, result, planning), European country codes (supports both ISO-2 like DE, FR, NL and ISO-3 like DEU, FRA, NLD), full-text keyword, CPV sector prefixes (e.g., 72 IT, 48 Software, 45 Construction, 33 Medical), contract nature, active future deadlines, minimum contract value, publication lookback window, or direct TED publication numbers. Power users can also supply a raw TED expert query.
3. Automatic 24-Language Normalization: Flattens TED multilingual title, buyer, and winner dictionaries automatically, prioritizing your preferred EU language (default English) with clean fallback to the original published language.
4. Full Tender & Award Intelligence: Captures active lot deadlines, estimated and awarded contract values, CPV arrays, buyer contact emails, winning supplier rosters with company identifiers and websites, plus official HTML, PDF, and XML document URLs.

Common Use Cases

1. Daily European Public Tender Alerts: Schedule recurring runs filtered by target countries, CPV prefixes, keywords, and onlyOpenDeadlines to feed fresh EU bid opportunities into Slack, email, or CRM pipelines.
2. Public-Sector Contract Winner Lead Generation: Set formType to result to discover companies winning high-value European public contracts, complete with winning supplier names, registration IDs, websites, and contract values.
3. Cross-Border Procurement Analytics: Combine standardized EU TED feeds with US and UK public procurement data for market sizing and incumbent tracking.

Output Fields

Each exported record includes: publicationNumber, noticeIdentifier, procedureIdentifier, publicationDate, formType, noticeType, contractNature, officialLanguages, title, buyerName, allBuyerNames, buyerCountry, allBuyerCountries, buyerEmail, allBuyerEmails, primaryValue, currency, totalValue, estimatedProcedureValue, estimatedLotsTotalValue, resultValue, isOpenNow, nextDeadline, allDeadlines, cpvCodes, cpvCodesSummary, winnerNames, winnerNamesSummary, winnerIdentifiers, winnerCountries, winnerWebsites, noticeUrl, pdfUrl, xmlUrl.
