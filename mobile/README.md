# Mobile app (Expo / React Native, TypeScript)

**Status: planned (Stages 6–7). Empty on purpose.**

One app for Android and iPhone, with two kinds of users:

- **Health workers:** patient list sorted by risk, intake (symptoms,
  readings, history, medicines, allergies), analysis results, alerts.
- **Patients:** enter their own readings and symptoms, see simple
  guidance and emergency numbers. Patients do **not** see a list of
  possible conditions (decision D4).

The app holds **no secrets**. It signs in through Supabase and asks the
Python engine for analysis. The Claude key never reaches a phone.

See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), Part B.
