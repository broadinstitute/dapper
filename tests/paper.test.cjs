/* The paper viewer's resolver: from a DAPPER document to what is drawn. No DOM and no PDF.
 * Run: node --test tests/paper.test.cjs (no npm dependencies). */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const R = require('../portal/paper_resolver.js');

const region = (page, x0, y0, x1, y1) => ({ page, x0, y0, x1, y1 });
const TEXT = 'To test the idea, cells were treated. Release fell by 40%.';
function doc() {
  return {
    publications: [{ id: 'pub', title: 'A small paper', citation: 'Someone. A small paper. Journal 1, 2 (2026).' }],
    files: [{ id: 'pdf', filename: 'paper.pdf', sha256: 'ab'.repeat(32), location: 'https://example.org/paper.pdf' }],
    activities: [{ id: 'fetch', name: 'Fetch paper.pdf', command: 'curl -o paper.pdf https://example.org/paper.pdf' },
                 { id: 'authoring', name: 'Research and authoring', activity_type: 'publication_authoring' },
                 { id: 'assay', name: 'Release assay', steps: [{ technique: 'OBI:0000274',
                     participants: [{ participation: 'HAS_INPUT', entity: 'CHEBI:17234', role: 'OBI:0000847',
                                      has_quantitative_value: { has_numeric_value: 16.7, has_unit: 'UO:0000063' } },
                                    { participation: 'HAS_INPUT', entity_label: 'an in-house construct' }],
                     attributes: [{ setting: 'REPLICATE_COUNT', has_quantitative_value: { has_numeric_value: 6 } }] }] }],
    propositions: [{ id: 'prop', statement: 'Release fell by 40% in treated cells.', proposition_kind: 'RESULT' }],
    claim_scores: [{ id: 'score', metric: 'change in release', value: 40, unit: '%', value_qualifier: 'APPROXIMATELY', sample_size: 6, sample_unit: 'cultures' }],
    claims: [{ id: 'claim', proposition: 'prop', assertion_strength: 'SUGGESTED', has_score: ['score'], was_generated_by: 'assay' }],
    questions: [{ id: 'question', text: 'Does treatment change release?' }],
    scientific_accounts: [{ id: 'report', account_kind: 'REPORT', framing: ['question'], component_claims: ['claim'] },
                          { id: 'method', account_kind: 'PROCEDURE', describes: ['assay'] }],
    paragraphs: [
      { id: 'p1', scientific_account: 'report', publication: 'pub', text: TEXT, location: 'main-01: Results', value_locators: ['loc1'],
        citations: [{ target_id: 'question', start: 0, end: 16 }, { target_id: 'claim', start: 38, end: 58 }] },
      { id: 'p2', scientific_account: 'method', publication: 'pub', text: 'Glucose was added.', location: 'methods-01: Methods', value_locators: ['loc2'],
        pointers: [{ pointer_kind: 'STEP', target: 'assay', locator: '1', start: 0, end: 18 },
                   { pointer_kind: 'REFERENCE', start: 0, end: 7 }] }],
    value_locators: [
      { id: 'loc1', file: 'pdf', value_text: TEXT, regions: [region(1, 10, 100, 200, 110), region(1, 10, 88, 120, 98)],
        spans: [{ start: 0, end: 16, regions: [region(1, 10, 100, 80, 110)] }, { start: 38, end: 58, not_located: true }] },
      { id: 'loc2', file: 'pdf', value_text: 'Glucose was added.', regions: [region(3, 10, 50, 90, 60)],
        spans: [{ start: 0, end: 18, regions: [region(3, 10, 50, 90, 60)] }] }],
    account_collections: [{ id: 'col', publication: 'pub', members: ['report', 'method'] }],
    has_file_edges: [{ subject: 'pub', predicate: 'dapper:hasFile', object: 'pdf' }],
    was_generated_by_edges: [{ subject: 'pdf', predicate: 'prov:wasGeneratedBy', object: 'fetch' }],
  };
}

test('one walk goes from the publication to its file, its accounts in order, and their places', () => {
  const r = R.resolve(doc());
  assert.deepEqual(r.problems, []);
  assert.equal(r.publication.title, 'A small paper');
  assert.equal(r.file.filename, 'paper.pdf');
  assert.equal(r.fetched, 'curl -o paper.pdf https://example.org/paper.pdf');
  assert.deepEqual(r.accounts.map((a) => a.kind), ['REPORT', 'PROCEDURE']);
  assert.deepEqual(r.counts, { accounts: 2, paragraphs: 2, items: 3, located: 2, notLocated: 1 });
});

test('a framing, a claim and a step each carry their words, their regions and only the facts that tell them apart', () => {
  const [report, method] = R.resolve(doc()).accounts;
  const [framing, claim] = report.items;
  assert.equal(framing.type, 'framing');
  assert.equal(framing.framing, 'Question');
  assert.equal(framing.regions.length, 1);
  assert.equal(claim.title, 'Release fell by 40% in treated cells.');
  assert.equal(claim.located, false);
  assert.deepEqual(claim.facts.map((f) => f.label + ' ' + f.value), [
    'put as suggested', 'value ~ 40 %, n = 6 cultures (change in release)', 'from Release assay']);
  const step = method.items[0];
  assert.equal(step.type, 'step');
  assert.equal(step.number, 1);
  assert.deepEqual(step.facts.map((f) => [f.label, f.value, f.typed]), [
    ['technique', 'OBI:0000274', true], ['input', 'CHEBI:17234, 16.7 UO:0000063', true],
    ['input', 'an in-house construct', false], ['setting', 'replicate count: 6', true]]);
  assert.equal(step.facts[1].role, 'OBI:0000847');
  assert.equal(method.items.length, 1, 'a reference pointer is not an item');
  assert.deepEqual(method.describes, ['Release assay']);
});

test('a point on a page finds the most specific record drawn there', () => {
  const r = R.resolve(doc());
  const [report, method] = r.accounts;
  assert.equal(R.hitTest(r, 1, 50, 105, null).item, report.items[0]);
  const paragraphOnly = R.hitTest(r, 1, 150, 105, null);
  assert.equal(paragraphOnly.account, report);
  assert.equal(paragraphOnly.item, null);
  assert.equal(R.hitTest(r, 3, 50, 55, null).account, method);
  assert.equal(R.hitTest(r, 2, 50, 55, null), null);
  assert.deepEqual(R.pagesOf(R.accountRegions(report)), [1]);
});

test('a document with nothing located says what to do, and a locator on another file is not drawn', () => {
  const bare = doc();
  delete bare.value_locators;
  for (const p of bare.paragraphs) delete p.value_locators;
  assert.match(R.resolve(bare).problems.join(' '), /locate_in_pdf/);
  const other = doc();
  other.files.push({ id: 'pdf2', filename: 'other.pdf' });
  other.value_locators[1].file = 'pdf2';
  const r = R.resolve(other);
  assert.match(r.problems.join(' '), /name 2 files/);
  assert.equal(r.accounts[1].paragraphs[0].located, false);
});

test('any record can be followed to the records it names and back, and found on the page', () => {
  const r = R.resolve(doc());
  const g = r.graph;
  const out = (id) => g.out.get(id).map((l) => l.field + ' ' + l.id);
  assert.ok(out('claim').includes('has score score') && out('claim').includes('was generated by assay'));
  assert.deepEqual(out('pdf'), ['was generated by fetch'], 'an edge is a link like a field');
  assert.ok(g.into.get('claim').some((l) => l.id === 'p1' && l.field === 'citations'), 'inline citations link the paragraph to the claim');
  assert.ok(g.into.get('assay').some((l) => l.id === 'p2' && l.field === 'pointers'));
  assert.equal(R.labelOf(g, 'claim'), 'Release fell by 40% in treated cells.');
  assert.equal(R.labelOf(g, 'score'), '~ 40 %, n = 6 cultures (change in release)');
  assert.equal(R.humanize('prov:wasGeneratedBy'), R.humanize('was_generated_by'));
  const places = R.placesOf(r, g);
  assert.equal(places.get('report').length, 2, "an account is where its paragraphs are");
  assert.equal(places.get('question').length, 1);
  assert.deepEqual(places.get('assay').map((p) => [p.region.page, p.kind]), [[3, 'PROCEDURE']], 'an experiment is where its steps are stated');
  assert.equal(places.get('score'), undefined, 'the claim behind this score was not found on the page');
});

test('the built page inlines the resolver it was tested with', () => {
  const html = fs.readFileSync(path.join(__dirname, '../portal/paper.html'), 'utf8');
  const source = fs.readFileSync(path.join(__dirname, '../portal/paper_resolver.js'), 'utf8');
  assert.ok(html.includes(source.replace(/<\/script/g, '<\\/script')));
  assert.ok(!/src=["']https?:/.test(html), 'the page fetches no script from the network');
  assert.ok(html.includes('isEvalSupported: false'), 'the bundled PDF.js predates the fix for CVE-2024-4367; the mitigation stays on');
});

test('a score reads as its value, or as the statistics it reports without one', () => {
  assert.equal(R.scoreText({ value: 40, unit: '%', value_qualifier: 'APPROXIMATELY', metric: 'reduction' }), '~ 40 % (reduction)');
  assert.equal(R.scoreText({ value: 30, value_qualifier: 'LESS_THAN', value_approximate: true, metric: 'patients' }), '< ~30 (patients)');
  assert.equal(R.scoreText({ value: 1.59, interval_lower: 1.53, interval_upper: 1.65, p_value: 0.001, p_value_qualifier: 'LESS_THAN' }),
    '1.59 (1.53–1.65), P < 0.001');
  assert.equal(R.scoreText({ p_value: 0.05, p_value_qualifier: 'LESS_THAN', sample_size: 7, sample_unit: 'donors',
    statistical_test: 'two-sided Wilcoxon test' }), 'P < 0.05, n = 7 donors, two-sided Wilcoxon test');
  assert.equal(R.scoreText({ interval_lower: 1.62, interval_upper: 1.88, metric: 'hazard ratio' }), '1.62–1.88 (hazard ratio)');
});

test('a panel is named by its figure and its label', () => {
  const d = { files: [{ id: 'fig2', name: 'Fig. 2' }], panels: [{ id: 'p', part_of: 'fig2', panel_label: 'b' }] };
  const g = R.buildGraph(d);
  assert.equal(R.labelOf(g, 'p'), 'Fig. 2b');
  assert.equal(g.nodes.get('p').type, 'Panel');
});
