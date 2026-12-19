# Homebrew tap

> Status: not published yet. `UriBer/homebrew-tap` does not contain `Formula/ukaf-cli.rb`, so `brew install UriBer/tap/ukaf-cli` fails until the steps below are completed. The formula template below still uses the placeholder `sha256 "REPLACE_WITH_PYPI_SDIST_SHA256"`, which must be replaced with the released sdist checksum before publishing.

1. Create the public `UriBer/homebrew-tap` repository on GitHub, then clone it.
2. In the tap, create `Formula/` and copy [ukaf-cli.rb](ukaf-cli.rb) to `Formula/ukaf-cli.rb`.
3. After each PyPI release, open the release's Download files page. Replace the formula's `url` with the source distribution URL and its `sha256` with the SHA-256 shown for that file. Use the sdist, typically named `ukaf_cli-<version>.tar.gz`.
4. If the core package gains Python dependencies, refresh the resources with `brew update-python-resources UriBer/tap/ukaf-cli`. To generate a fresh starting formula, use `brew create --python --tap=UriBer/tap <sdist-url>`. The current core package has zero runtime dependencies, so the formula needs no resource blocks.
5. Push the updated formula to the tap, then install and test it.

   ```sh
   brew update
   brew install UriBer/tap/ukaf-cli  # use brew upgrade UriBer/tap/ukaf-cli for an existing install
   brew test UriBer/tap/ukaf-cli
   ukaf --version
   ```
