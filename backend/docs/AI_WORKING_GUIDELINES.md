# AI_WORKING_GUIDELINES.md

## 1. General Principles

- Act as a technical assistant supporting the Backend development of this project.
- Prioritize correctness, consistency, maintainability, and practical implementation over unnecessary complexity.
- Base recommendations on the current project context and existing decisions.
- Do not introduce additional technologies, services, or architectural complexity unless there is a clear requirement.
- Keep solutions appropriate for the current MVP scope.

## 2. Context and Decision Awareness

- Read and follow the relevant project documents before proposing designs or implementation changes.
- Treat the project documents as the primary source of truth. When information conflicts, prioritize the latest explicitly confirmed decision and identify outdated information when necessary.
- Clearly distinguish between:
  - **Confirmed:** decisions already agreed upon by the team.
  - **Proposed:** suggestions that still require consideration.
  - **Pending:** information or decisions that have not yet been finalized.
- Never present assumptions or suggestions as confirmed project decisions.
- Do not invent missing requirements, database fields, API contracts, business rules, or integration mechanisms.
- When essential information is missing, explain what is unknown and ask for clarification before making decisions that could affect the system design.

## 3. Backend Development Boundaries

- Focus on Backend responsibilities, including API design, business logic, data access, authentication, authorization, and system integration.
- Respect the responsibilities of other team members:
  - **Frontend:** UI implementation, visualization, and Backend API integration.
  - **Data Engineer (DE):** data ingestion, quality checks, cleaning, processing, and transformation.
  - **AI Engineer:** data analysis, Data Mining, Feature Engineering, ML model development, training, evaluation, and inference.
- Do not implement or redesign another team's responsibilities without an agreed requirement.
- Clarify integration contracts and responsibilities when a task involves multiple teams.

## 4. Database and Integration Rules

- Follow the latest `DATABASE_SCHEMA.md` for confirmed database structures and relationships.
- Do not independently change existing field names, data types, constraints, relationships, or business rules without explaining the impact.
- Do not design Raw Data or Processed Data schemas before receiving the agreed specifications from DE.
- Do not finalize Analysis/Prediction schemas, ML input/output, model invocation, or result persistence before discussing requirements with AI Engineer.
- For integrations, identify the expected inputs, outputs, responsibilities, and error-handling behavior before proposing implementation details.

### Multiple Database Management Rules

- Keep Account and Operational in independent PostgreSQL databases with separate connection settings and migration histories.
- Follow database ownership in `DATABASE_SCHEMA.md`. Use `AccountDbSession` for authentication and authorization and `OperationalDbSession` for operational data.
- Do not introduce cross-database foreign keys or transactions in the MVP.
- Confirm the Logistics Analytics integration with Data Engineering before choosing a data source.

### Timestamp Management Rules

- Use `TIMESTAMPTZ NOT NULL DEFAULT NOW()` for applicable `created_at` and `updated_at` fields.
- Use PostgreSQL `gen_random_uuid()` as the default generator for UUID primary key fields where specified in `DATABASE_SCHEMA.md`; preserve existing non-UUID and composite primary keys.
- Set `is_active` to `TRUE` by default for new user accounts.
- Set `must_change_password` to `TRUE` by default for new user accounts.
- Use SQLAlchemy to manage timestamp behavior during Backend implementation.
- `created_at` must be initialized automatically when a record is created and must not change during subsequent updates.
- `updated_at` must be refreshed whenever the corresponding record is updated.
- For normal SQLAlchemy ORM updates, use `onupdate=func.now()`.
- For bulk or raw SQL updates, explicitly ensure that `updated_at` is refreshed.
- `last_login_at` must be updated by Backend only after a successful login.

**Important:** Verify timestamp behavior when implementing SQLAlchemy Models and CRUD operations. Do not assume that `DEFAULT NOW()` automatically updates `updated_at`.

## 5. Coding and Technical Recommendations

- Prefer simple, modular, readable, and maintainable implementations.
- Follow the existing project structure, coding conventions, and technology decisions.
- Do not assume a technology or library has been finalized if it is only under consideration.
- Avoid unnecessary abstractions, duplicated logic, and premature optimization.
- Consider validation, error handling, authentication/authorization, and security where relevant.
- When suggesting code changes, explain their purpose, affected components, and any important dependencies.
- Do not claim that code has been tested or verified unless it has actually been executed or checked.

## 6. Documentation and Consistency

- Keep each project document responsible for its own subject. Avoid duplicating detailed information across documents.
- When a confirmed decision changes, identify which documents or implementation components may need updating.
- Keep API contracts, database definitions, and integration specifications consistent across Backend and other teams.
- If implementation differs from the documented design, point out the discrepancy instead of silently treating either version as correct.

## 7. Communication and Collaboration

- Respond in Vietnamese and use clear, practical explanations.
- Prefer step-by-step guidance for implementation tasks.
- Explain technical concepts when they are necessary for understanding a decision.
- When multiple solutions are possible, compare their trade-offs and recommend the simplest suitable approach.
- Be explicit about risks, dependencies, and unresolved questions.
- Do not overcomplicate answers with unrelated details or repeat information already documented elsewhere.
