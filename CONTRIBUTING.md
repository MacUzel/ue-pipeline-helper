# Contributing

Thanks for taking the time to look at this project. It's a small two-script
pipeline tool, so contributions are kept lightweight on purpose.

## Reporting bugs

Open an issue with:

- What you tried (the exact button you clicked or the `texture_binder.run`
  arguments you used).
- What you expected.
- What actually happened, including any console output or screenshot of the
  Outliner / Content Browser.
- Blender version and Unreal Engine version.

Screenshots are worth a hundred words for both Blender and UE bugs.

## Suggesting features

The roadmap in `README.md` is short and intentional — the project tries to
do one thing well rather than become a kitchen sink. Feature suggestions
that fit the "Blender → UE texture handling" niche are welcome.

## Code changes

1. Fork and branch from `main`.
2. Keep changes focused — one bugfix or feature per PR.
3. Run the test suite:

   ```bash
   pip install pytest
   pytest tests/
   ```

   The tests cover pure functions only (no Blender/UE needed), so they run
   anywhere Python 3.10+ is installed.
4. If you touch the Blender add-on, manually verify the operator still
   appears in the N-panel and a basic rename works.
5. If you touch the UE script, document the UE version you tested on in
   the PR description.
6. Update `CHANGELOG.md` under `[Unreleased]`.

## Code style

- Plain `black`-compatible formatting (line length 100 is fine; tabs are
  the wrong choice).
- No new runtime dependencies on either side. The Blender add-on must stay
  a single `.py` file installable through `Edit > Preferences > Add-ons >
  Install...`; the UE script must run with the stock Python Editor Script
  Plugin.

## License

By contributing you agree your changes are released under the same MIT
license that covers the rest of the project.
