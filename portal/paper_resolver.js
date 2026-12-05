/* Paper viewer: from a parsed DAPPER document to what is drawn.
 *
 * One walk, with no DOM and no PDF in it, so it runs under Node for tests and is the interface a hosted
 * viewer would call with a publication id:
 *
 *   Publication -> its File (has_file edge) -> AccountCollection -> accounts, in order
 *     -> the Paragraphs that express each account -> the paragraph's ValueLocator
 *        -> regions of the paragraph, and of every span a Claim, a framing or a step is stated in
 *
 * Coordinates stay as the document gives them: PDF default user space (points, origin lower-left, y up,
 * pages from 1). The page turns them into pixels with the PDF viewport.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.PaperResolver = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const FRAMINGS = { questions: 'Question', knowledge_gaps: 'Gap', hypotheses: 'Hypothesis' };

  function indexDocument(doc) {
    const byId = new Map();
    for (const [group, rows] of Object.entries(doc || {})) {
      if (!Array.isArray(rows) || group.endsWith('_edges')) continue;
      for (const r of rows) if (r && typeof r === 'object' && r.id) byId.set(r.id, { group, record: r });
    }
    return byId;
  }

  function list(v) { return Array.isArray(v) ? v : v == null ? [] : [v]; }

  /** The quantity of a participant or setting, as "0.5 UO:0000064". */
  function quantity(q) {
    if (!q || typeof q !== 'object') return '';
    const bound = { GREATER_THAN: '> ', AT_LEAST: '≥ ', LESS_THAN: '< ', AT_MOST: '≤ ', APPROXIMATELY: '~ ' }[q.value_qualifier] || '';
    return bound + q.has_numeric_value + (q.has_unit || q.unit_label ? ' ' + (q.has_unit || q.unit_label) : '');
  }

  /** A step's structured content as short facts, in the order the record gives them. */
  function stepFacts(step, byId) {
    const facts = [];
    const nameOf = (id) => (byId.get(id) && (byId.get(id).record.name || byId.get(id).record.citation)) || id;
    if (step.has_part) facts.push({ label: 'runs', value: nameOf(step.has_part), ref: step.has_part });
    if (step.technique || step.technique_label) facts.push({ label: 'technique', value: step.technique || step.technique_label, typed: !!step.technique });
    for (const p of list(step.participants)) {
      const how = String(p.participation || '').toLowerCase().replace(/_/g, ' ').replace(/^has /, '');
      const what = p.entity ? (byId.has(p.entity) ? nameOf(p.entity) : p.entity) : p.entity_label;
      facts.push({ label: how, value: [what, quantity(p.has_quantitative_value)].filter(Boolean).join(', '), role: p.role || null, typed: !!p.entity });
    }
    for (const a of list(step.attributes)) {
      const kind = a.has_attribute_type || String(a.setting || '').toLowerCase().replace(/_/g, ' ');
      const value = a.has_quantitative_value ? quantity(a.has_quantitative_value) : (a.has_qualitative_value || a.value_label);
      facts.push({ label: 'setting', value: kind + ': ' + value, typed: !a.value_label });
    }
    return facts;
  }

  function scoreText(score) {
    if (!score) return '';
    const bound = { GREATER_THAN: '> ', AT_LEAST: '≥ ', LESS_THAN: '< ', AT_MOST: '≤ ', APPROXIMATELY: '~ ' }[score.value_qualifier] || '';
    // "less than around 30": a bound that is itself approximate
    const approx = score.value_approximate && /^(GREATER|AT_LEAST|LESS|AT_MOST)/.test(score.value_qualifier || '') ? '~' : '';
    // A score may report statistics without a point estimate ("n = 7, P < 0.05"), or a span of estimates.
    const parts = [];
    const hasValue = score.value != null;
    if (hasValue) parts.push(bound + approx + score.value + (score.unit ? ' ' + score.unit : ''));
    if (score.interval_lower != null && score.interval_upper != null) {
      const span = score.interval_lower + '–' + score.interval_upper + (!hasValue && score.unit ? ' ' + score.unit : '');
      parts.push(hasValue ? '(' + span + ')' : span);
    }
    const stats = [];
    if (score.p_value != null) {
      const sign = { LESS_THAN: '< ', AT_MOST: '≤ ', GREATER_THAN: '> ', AT_LEAST: '≥ ' }[score.p_value_qualifier] || '= ';
      stats.push('P ' + sign + score.p_value);
    }
    if (score.sample_size != null) stats.push('n = ' + score.sample_size + (score.sample_unit ? ' ' + score.sample_unit : ''));
    if (!hasValue && score.statistical_test) stats.push(score.statistical_test);
    const out = [parts.join(' '), ...stats].filter(Boolean).join(', ');
    return score.metric ? out + ' (' + score.metric + ')' : out;
  }

  /**
   * Everything the viewer shows, or a list of reasons it cannot.
   * Returns { publication, file, collection, accounts: [...], counts, problems: [...] }.
   */
  function resolve(doc) {
    const problems = [];
    const byId = indexDocument(doc);
    const collection = list(doc && doc.account_collections)[0] || null;
    const accountIds = collection ? list(collection.members) : list(doc && doc.scientific_accounts).map((a) => a.id);
    if (!accountIds.length) problems.push('The document has no scientific accounts.');
    const publicationId = collection && collection.publication
      || (list(doc && doc.paragraphs)[0] || {}).publication || null;
    const publication = publicationId && byId.has(publicationId) ? byId.get(publicationId).record : null;

    // the file the regions were measured on: the one the locators name, which the publication should have
    const locatorFiles = new Set(list(doc && doc.value_locators).filter((v) => v.regions || v.spans).map((v) => v.file));
    const fileEdges = list(doc && doc.has_file_edges).filter((e) => e.subject === publicationId).map((e) => e.object);
    const fileId = [...locatorFiles].find((f) => fileEdges.includes(f)) || [...locatorFiles][0] || fileEdges[0] || null;
    const file = fileId && byId.has(fileId) ? byId.get(fileId).record : null;
    if (!locatorFiles.size) problems.push('No paragraph of this document has been located in a PDF. Run tools/locate_in_pdf.py on it first.');
    if (locatorFiles.size > 1) problems.push('The locators name ' + locatorFiles.size + ' files; showing the one the publication has.');
    const fetch = file ? list(doc.was_generated_by_edges).filter((e) => e.subject === file.id).map((e) => byId.get(e.object)).filter(Boolean)[0] : null;
    const fetched = fetch ? (fetch.record.command || fetch.record.description || null) : null;

    const paragraphsOf = new Map();
    for (const p of list(doc && doc.paragraphs)) {
      if (!paragraphsOf.has(p.scientific_account)) paragraphsOf.set(p.scientific_account, []);
      paragraphsOf.get(p.scientific_account).push(p);
    }
    const counts = { accounts: 0, paragraphs: 0, items: 0, located: 0, notLocated: 0 };
    const accounts = [];
    for (const accountId of accountIds) {
      const entry = byId.get(accountId);
      if (!entry) { problems.push('Account ' + accountId + ' is held in another document.'); continue; }
      const account = entry.record;
      const out = { id: account.id, kind: account.account_kind || 'UNSPECIFIED', name: account.name || '', context: account.context || '',
                    paragraphs: [], items: [] };
      for (const paragraph of paragraphsOf.get(account.id) || []) {
        const locatorId = list(paragraph.value_locators).find((v) => byId.has(v) && (!fileId || byId.get(v).record.file === fileId));
        const locator = locatorId ? byId.get(locatorId).record : null; // one locator per file; draw the one on the chosen file
        const onThisFile = locator && (!fileId || locator.file === fileId);
        const spanRegions = new Map();
        if (onThisFile) for (const s of list(locator.spans)) spanRegions.set(s.start + ':' + s.end, s);
        const regionsOf = (span) => {
          const hit = spanRegions.get(span.start + ':' + span.end);
          return hit && !hit.not_located ? list(hit.regions) : [];
        };
        out.paragraphs.push({ id: paragraph.id, location: paragraph.location || '', regions: onThisFile ? list(locator.regions) : [],
                              located: !!(onThisFile && list(locator.regions).length) });
        counts.paragraphs += 1;
        const text = paragraph.text || '';
        const push = (item) => {
          item.account = account.id;
          item.paragraph = paragraph.id;
          item.located = item.regions.length > 0;
          counts.items += 1;
          counts[item.located ? 'located' : 'notLocated'] += 1;
          out.items.push(item);
        };
        for (const c of list(paragraph.citations)) {
          const target = byId.get(c.target_id);
          const quote = text.slice(c.start, c.end);   // offsets are code points; these papers have no astral characters in spans
          if (!target) { push({ type: 'claim', id: c.target_id, title: quote, quote, external: true, regions: regionsOf(c), facts: [] }); continue; }
          const r = target.record;
          if (target.group === 'claims') {
            const proposition = byId.has(r.proposition) ? byId.get(r.proposition).record : {};
            const scores = list(r.has_score).map((s) => byId.get(s)).filter(Boolean).map((s) => scoreText(s.record));
            // Only what tells one claim from the next: a hedge, a number, the experiment behind it. A flatly
            // asserted claim written by the paper's authors is the default and is not repeated on every row.
            const facts = [];
            if (r.assertion_strength && r.assertion_strength !== 'ASSERTED') facts.push({ label: 'put as', value: r.assertion_strength.toLowerCase(), typed: true });
            for (const s of scores) facts.push({ label: 'value', value: s, typed: true });
            const activity = byId.get(r.was_generated_by);
            if (activity && activity.record.name && activity.record.activity_type !== 'publication_authoring')
              facts.push({ label: 'from', value: activity.record.name, ref: r.was_generated_by, typed: true });
            const cited = list(r.has_evidence).map((e) => byId.get(e)).filter((e) => e && e.record.reference).length;
            if (cited) facts.push({ label: 'cites', value: cited + (cited === 1 ? ' work' : ' works'), typed: true });
            push({ type: 'claim', id: r.id, title: r.statement || proposition.statement || quote, quote, regions: regionsOf(c), facts });
          } else if (FRAMINGS[target.group]) {
            push({ type: 'framing', framing: FRAMINGS[target.group], id: r.id, title: r.text || r.gap_description || quote, quote,
                   regions: regionsOf(c), facts: [] });
          }
        }
        for (const p of list(paragraph.pointers)) {
          if (p.pointer_kind !== 'STEP' || !byId.has(p.target)) continue;
          const activity = byId.get(p.target).record;
          const n = parseInt(p.locator, 10);
          const step = list(activity.steps)[n - 1];
          if (!step) continue;
          push({ type: 'step', id: activity.id + '#' + n, activityId: activity.id, activity: activity.name || activity.id, number: n,
                 title: text.slice(p.start, p.end), quote: text.slice(p.start, p.end), regions: regionsOf(p), facts: stepFacts(step, byId) });
        }
      }
      for (const d of list(account.describes)) {
        const target = byId.get(d);
        out.describes = out.describes || [];
        out.describes.push(target ? (target.record.name || target.record.filename || d) : d);
      }
      counts.accounts += 1;
      accounts.push(out);
    }
    return { publication, file, fetched, collection, accounts, counts, problems, graph: buildGraph(doc) };
  }

  // ---- the whole document as a graph, for following any record to the records it names ------------------------
  const GROUP_TYPES = {
    publications: 'Publication', persons: 'Person', organizations: 'Organization', files: 'File', activities: 'Activity',
    datasets: 'Dataset', claims: 'Claim', propositions: 'Proposition', claim_scores: 'ClaimScore', evidence_items: 'EvidenceItem',
    questions: 'Question', hypotheses: 'Hypothesis', knowledge_gaps: 'KnowledgeGap', scientific_accounts: 'ScientificAccount',
    paragraphs: 'Paragraph', value_locators: 'ValueLocator', account_collections: 'AccountCollection', causal_links: 'CausalLink',
    causal_variables: 'CausalVariable', genotype_variables: 'GenotypeVariable', panels: 'Panel',
  };
  function typeOfGroup(group) {
    return GROUP_TYPES[group] || String(group).replace(/s$/, '').split('_').map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join('');
  }
  /** "was_generated_by", "prov:wasGeneratedBy" -> "was generated by": one name for a field and the edge it mirrors. */
  function humanize(field) {
    return String(field).replace(/^[A-Za-z]+:/, '').replace(/([a-z])([A-Z])/g, '$1 $2').replace(/_/g, ' ').toLowerCase();
  }

  /**
   * Every record by id, with the records it names (`out`) and the records that name it (`into`). A link is any
   * field of a record, at any depth (steps, citations, pointers), whose value is the id of another record of the
   * document, and every edge of an `*_edges` group. A field and the edge that repeats it count once.
   */
  function buildGraph(doc) {
    const nodes = new Map();
    for (const [group, rows] of Object.entries(doc || {})) {
      if (!Array.isArray(rows) || group.endsWith('_edges')) continue;
      for (const r of rows) if (r && typeof r === 'object' && r.id) nodes.set(r.id, { id: r.id, group, type: typeOfGroup(group), record: r });
    }
    const out = new Map(), into = new Map(), seen = new Set();
    const add = (from, to, field) => {
      if (from === to || !nodes.has(to)) return;
      const label = humanize(field);
      const key = from + '\u0000' + to + '\u0000' + label;
      if (seen.has(key)) return;
      seen.add(key);
      if (!out.has(from)) out.set(from, []);
      out.get(from).push({ id: to, field: label });
      if (!into.has(to)) into.set(to, []);
      into.get(to).push({ id: from, field: label });
    };
    const walk = (from, field, v) => {
      if (typeof v === 'string') add(from, v, field);
      else if (Array.isArray(v)) for (const x of v) walk(from, field, x);
      else if (v && typeof v === 'object') for (const x of Object.values(v)) walk(from, field, x);
    };
    for (const node of nodes.values()) for (const [k, v] of Object.entries(node.record)) if (k !== 'id') walk(node.id, k, v);
    for (const [group, rows] of Object.entries(doc || {})) {
      if (!group.endsWith('_edges') || !Array.isArray(rows)) continue;
      for (const e of rows) if (e && nodes.has(e.subject)) add(e.subject, e.object, e.predicate || group.replace(/_edges$/, ''));
    }
    return { nodes, out, into };
  }

  /** A short human name for any record. */
  function labelOf(graph, id) {
    const node = graph.nodes.get(id);
    if (!node) return id;
    const r = node.record;
    const prop = r.proposition && graph.nodes.get(r.proposition);
    switch (node.type) {
      case 'Claim': return r.statement || (prop && prop.record.statement) || id;
      case 'Hypothesis': return r.text || (prop && prop.record.statement) || id;
      case 'ClaimScore': return scoreText(r) || id;
      case 'EvidenceItem': return r.explanation || 'Evidence';
      case 'Publication': return r.title || r.citation || r.name || id;
      case 'Paragraph': return (r.location || '').replace(/^[a-z]+-\d+:\s*/, '') || (r.text || '').slice(0, 80) || id;
      case 'Person': return r.name || [r.given_name, r.family_name].filter(Boolean).join(' ') || id;
      case 'ValueLocator': { const f = graph.nodes.get(r.file); return 'Place in ' + (f ? f.record.filename || f.record.name || 'a file' : 'a file'); }
      case 'Panel': { const f = graph.nodes.get(r.part_of); return (f ? f.record.name || f.record.filename || 'Figure' : 'Panel ') + (r.panel_label || ''); }
      default: return r.name || r.title || r.statement || r.text || r.gap_description || r.description || r.filename || r.citation || id;
    }
  }

  /**
   * Where any record shows in the paper: the regions of every claim, framing or step that is it or names it
   * within two links (a claim's score and evidence, the work that evidence cites, the experiment it came from),
   * and of every paragraph and account. Returns Map id -> [{ region, kind }].
   */
  function placesOf(resolved, graph) {
    const places = new Map();
    const put = (id, regions, kind) => {
      if (!regions.length) return;
      if (!places.has(id)) places.set(id, []);
      const list = places.get(id);
      for (const region of regions) list.push({ region, kind });
    };
    for (const account of resolved.accounts) {
      for (const p of account.paragraphs) { put(p.id, p.regions, account.kind); put(account.id, p.regions, account.kind); }
      for (const item of account.items) {
        const start = item.type === 'step' ? item.activityId : item.id;
        const reach = new Set([item.id, start]);
        let frontier = [start];
        for (let depth = 0; depth < 2; depth++) {
          const next = [];
          for (const id of frontier) for (const link of graph.out.get(id) || []) if (!reach.has(link.id)) { reach.add(link.id); next.push(link.id); }
          frontier = next;
        }
        for (const id of reach) put(id, item.regions, account.kind);
      }
    }
    return places;
  }

  /** The pages an account or an item touches, and the first of them: where the viewer scrolls to. */
  function pagesOf(regions) {
    return [...new Set(list(regions).map((r) => r.page))].sort((a, b) => a - b);
  }

  /** Every region of an account: its paragraphs', which are the union of what was found of them. */
  function accountRegions(account) {
    return account.paragraphs.flatMap((p) => p.regions);
  }

  /** Which item of which account is drawn at a point of a page (PDF user space), most specific first. */
  function hitTest(resolved, page, x, y, selectedAccount) {
    const inside = (r) => r.page === page && x >= r.x0 && x <= r.x1 && y >= r.y0 && y <= r.y1;
    const order = selectedAccount ? [selectedAccount, ...resolved.accounts.filter((a) => a !== selectedAccount)] : resolved.accounts;
    for (const account of order) {
      const item = account.items.find((i) => i.regions.some(inside));
      if (item) return { account, item };
    }
    for (const account of order) if (accountRegions(account).some(inside)) return { account, item: null };
    return null;
  }

  return { resolve, indexDocument, pagesOf, accountRegions, hitTest, stepFacts, scoreText, buildGraph, labelOf, placesOf, humanize, typeOfGroup };
});
