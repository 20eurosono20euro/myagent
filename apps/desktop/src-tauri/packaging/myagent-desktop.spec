# POC spec used by the T-03 container build (ADR-0023). Q-03 replaces it with
# the real Fedora package that also ships the myagentd daemon.
%global debug_package %{nil}

Name:           myagent-desktop
Version:        0.1.0
Release:        1%{?dist}
Summary:        mYagent desktop shell (Tauri 2 POC)
License:        Apache-2.0

%description
Minimal Tauri 2 desktop shell for mYagent, used to prove the build and RPM
packaging path on Fedora. The daemon is a separate systemd --user service.

%install
install -Dpm0755 %{_sourcedir}/myagent-desktop %{buildroot}%{_bindir}/myagent-desktop
install -Dpm0644 %{_sourcedir}/myagent.desktop %{buildroot}%{_datadir}/applications/myagent.desktop
install -Dpm0644 %{_sourcedir}/myagent.png %{buildroot}%{_datadir}/icons/hicolor/128x128/apps/myagent.png
install -Dpm0644 %{_sourcedir}/myagentd.service %{buildroot}%{_prefix}/lib/systemd/user/myagentd.service

%files
%{_bindir}/myagent-desktop
%{_datadir}/applications/myagent.desktop
%{_datadir}/icons/hicolor/128x128/apps/myagent.png
%{_prefix}/lib/systemd/user/myagentd.service

%changelog
* Tue Dec 22 2026 mYagent <dev@myagent.invalid> - 0.1.0-1
- POC package: Tauri 2 shell, .desktop entry, icon, myagentd user unit.
