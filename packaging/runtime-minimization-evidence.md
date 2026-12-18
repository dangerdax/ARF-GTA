# Runtime minimization evidence

Source: GitHub Actions run 50383168004, artifact 17265545475. Native closure and operational gate passed; scanner reported 49 HIGH and zero CRITICAL findings.

Observed native dependencies include libsqlite3.so.0, libuuid.so.1, libncursesw.so.6 and libtinfo.so.6. These correspond to 10 HIGH findings across four packages. Do not remove these libraries without replacing or removing their consumers and retesting. The remaining 39 findings are associated with packages not directly observed in the sampled native closure; this is not proof of safe removal because subprocesses, dynamic loading and configuration may require them.

Next experiment: construct a separate runtime root with explicit file allowlist and package ownership mapping, preserve package provenance and scan the actual image plus retained component SBOM. Compare against existing baseline with all operational gates. For SQLite and UUID, evaluate patched upstream builds or alternative maintained distributions; never conceal retained vulnerable components. No production approval.
