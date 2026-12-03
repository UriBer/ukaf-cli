class UkafCli < Formula
  include Language::Python::Virtualenv

  desc "Cost and delivery dashboard for AI coding-agent usage"
  homepage "https://github.com/UriBer/ukaf-cli"
  url "https://files.pythonhosted.org/packages/source/u/ukaf-cli/ukaf_cli-0.1.0.tar.gz"
  sha256 "REPLACE_WITH_PYPI_SDIST_SHA256"
  license "MIT"

  depends_on "python@3.13"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "ukaf #{version}", shell_output("#{bin}/ukaf --version")
  end
end
