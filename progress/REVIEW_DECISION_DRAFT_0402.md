# 0402 Scoping Review Decision Draft

## Positioning

This draft sets the default project-level decisions for the current corpus in
`data/0402`. It is written for a scoping review on pedestrian crossing,
pedestrian-vehicle interaction, gaze/attention, gap acceptance, and related
automation or interface studies.

The goal is to confirm the review boundary before running a full production
manuscript.

## Priority Order

These three decisions should be confirmed first:

1. `review_question_scope`
2. `eligibility_boundaries`
3. `primary_structure_axis`

## Decision Draft

### 1. Review Question and Scope

- `decision_id`: `review_question_scope`
- `status`: `proposed_default`
- `proposed_default`:
  Map how pedestrian crossing and pedestrian-vehicle interaction studies
  examine crossing decisions, gap acceptance, gaze and attention, and
  communication or environmental cues, with special attention to how study
  context changes the resulting evidence.
- `why_this_default`:
  The current corpus appears broad enough that a mapping-style scoping review
  is a better fit than a narrow causal review question.
- `needs_confirmation`:
  Confirm whether the review should include both conventional vehicle and
  automated vehicle studies, or whether the scope should narrow to one domain.

### 2. Eligibility Boundaries

- `decision_id`: `eligibility_boundaries`
- `status`: `proposed_default`
- `proposed_default`:
  Include full-text empirical, simulation, observational, experimental,
  eye-tracking, and behavior-modeling studies that analyze pedestrian crossing,
  pedestrian attention, yielding interaction, gap acceptance, or interface
  effects. Exclude unreadable files, placeholder/demo files, purely technical
  perception-system papers with no pedestrian behavior analysis, and sources
  that cannot be charted into study-level evidence.
- `why_this_default`:
  This keeps the review centered on human behavior and interaction rather than
  drifting into vehicle perception or control papers that do not answer the
  review question.
- `needs_confirmation`:
  Confirm whether to include conference papers and preprints when they contain
  substantive empirical findings.

### 3. Source Type Policy

- `decision_id`: `source_type_policy`
- `status`: `proposed_default`
- `proposed_default`:
  Keep journal articles and full conference papers in scope. Retain preprints
  only when no peer-reviewed version is available and the study is clearly
  relevant. Exclude editorials, opinion pieces, patents, and short abstracts.
- `why_this_default`:
  This is broad enough for a scoping review but still protects against weak or
  non-citable evidence sources dominating the synthesis.
- `needs_confirmation`:
  Confirm whether grey literature should be excluded entirely.

### 4. Time and Language Limits

- `decision_id`: `time_and_language_limits`
- `status`: `proposed_default`
- `proposed_default`:
  Do not impose a hard publication-year cutoff in the current local-corpus
  workflow. Prefer English full-text sources for the default manuscript unless
  the current corpus contains high-value non-English studies that should be
  retained explicitly.
- `why_this_default`:
  The current run is corpus-driven, and an artificial year cutoff could remove
  foundational studies before we know whether the corpus already has a natural
  temporal boundary.
- `needs_confirmation`:
  Confirm whether the final review should enforce a year window such as
  `2015-2026`, especially if the target outlet expects a recent evidence focus.

### 5. Primary Structure Axis

- `decision_id`: `primary_structure_axis`
- `status`: `proposed_default`
- `proposed_default`:
  Use `research themes` as the top-level structure. Treat methods, contexts,
  metrics, and samples as comparison dimensions inside each theme rather than
  parallel top-level chapters.
- `recommended_theme_set`:
  1. Traffic and environmental context
  2. Interface and design cues
  3. Gaze, attention, and perceptual behavior
  4. Crossing decision and gap acceptance
  5. Methodological differences, inconsistencies, and limitations
- `why_this_default`:
  This avoids the previous problem of mixing `task`, `factor`, `method`, and
  `dataset` at the same structural level.
- `needs_confirmation`:
  Confirm whether the final manuscript should keep these exact theme labels or
  rename them to match your target journal style.

### 6. Gap Priority Scheme

- `decision_id`: `gap_priority_scheme`
- `status`: `proposed_default`
- `proposed_default`:
  Prioritize scoping-review gap types in this order:
  1. context heterogeneity
  2. metric heterogeneity
  3. sample heterogeneity
  4. methodological heterogeneity
- `why_this_default`:
  These gap types are concrete, defensible, and easier to connect to future
  research directions than generic statements about unresolved claim
  differences.
- `needs_confirmation`:
  Confirm whether the review should foreground context and measurement issues,
  or whether sample/method gaps should carry equal weight.

### 7. Bibliography Governance

- `decision_id`: `bibliography_governance`
- `status`: `proposed_default`
- `proposed_default`:
  Auto-apply low-risk bibliographic fields such as DOI, venue, volume, issue,
  and pages. Keep `authors`, `title`, and `year` behind a manual confirmation
  gate. Allow partial gated apply only for the low-risk subset of
  `review_then_apply` candidates.
- `why_this_default`:
  Citation identity fields have the highest credibility risk, while structural
  fields such as DOI and pagination are safer to patch automatically.
- `needs_confirmation`:
  Confirm whether any identity fields should ever be auto-applied in this
  project.

### 8. Target Output Mode

- `decision_id`: `target_output_mode`
- `status`: `proposed_default`
- `proposed_default`:
  Produce a submission-oriented scoping review manuscript draft rather than an
  internal evidence memo. The writing should follow PRISMA-ScR logic, maintain
  formal methods and appendix sections, and avoid matrix-internal language in
  the reader-facing manuscript.
- `why_this_default`:
  This matches the current architecture shift away from extraction-report
  language and toward manuscript-style synthesis.
- `needs_confirmation`:
  Confirm whether the immediate target is a journal-ready draft, an internal
  review memo, or a protocol-style methods document.

## Recommended Working Defaults

If we need to proceed without further clarification, the safest working
defaults for the next full run are:

1. Keep both conventional and automated vehicle interaction studies in scope.
2. Include journals and full conference papers; retain preprints only when
   clearly relevant and unmatched by a published version.
3. Use a theme-led scoping review structure.
4. Prioritize context and metric heterogeneity as the main gap storyline.
5. Keep bibliography identity fields under manual confirmation.
6. Target a submission-oriented scoping review draft.
