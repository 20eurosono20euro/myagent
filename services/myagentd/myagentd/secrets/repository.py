"""Repository DB dei segreti di credenziale (collega il vault allo schema).

I segreti vivono solo in `credential_secrets` come ciphertext + DEK incapsulata;
questo repository è l'unico punto in cui il vault viene applicato alle righe DB.
L'AAD è ricostruita dai campi della riga (workspace, provider, credenziale,
versione): spostare o copiare il ciphertext altrove lo rende indecifrabile.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from myagentd.db.models import Credential, CredentialSecret
from myagentd.secrets.crypto import SealedSecret
from myagentd.secrets.errors import VaultDecryptError
from myagentd.secrets.vault import Vault


class CredentialSecretRepository:
    def __init__(self, session: Session, vault: Vault) -> None:
        self.session = session
        self.vault = vault

    # ------------------------------------------------------------------ helper
    def _credential(self, *, workspace_id: str, provider_id: str, credential_id: str) -> Credential:
        credential = self.session.get(Credential, credential_id)
        if credential is None:
            raise LookupError(f"credenziale {credential_id} inesistente")
        if credential.workspace_id != workspace_id or credential.provider_id != provider_id:
            raise VaultDecryptError("credenziale non coerente con workspace/provider richiesti")
        return credential

    def _rows(self, credential_id: str) -> list[CredentialSecret]:
        stmt = (
            select(CredentialSecret)
            .where(CredentialSecret.credential_id == credential_id)
            .order_by(CredentialSecret.version.desc())
        )
        return list(self.session.scalars(stmt))

    @staticmethod
    def _sealed(row: CredentialSecret) -> SealedSecret:
        return SealedSecret(
            kek_id=row.kek_id,
            dek_wrap_nonce=bytes(row.dek_wrap_nonce),
            wrapped_dek=bytes(row.wrapped_dek),
            nonce=bytes(row.nonce),
            ciphertext=bytes(row.ciphertext),
        )

    # ------------------------------------------------------------------ API
    def store(
        self,
        *,
        workspace_id: str,
        provider_id: str,
        credential_id: str,
        plaintext: str,
        version: int | None = None,
    ) -> CredentialSecret:
        """Cifra e salva un nuovo segreto (nuova versione se `version` è None)."""

        credential = self._credential(
            workspace_id=workspace_id, provider_id=provider_id, credential_id=credential_id
        )
        existing = self._rows(credential_id)
        if version is None:
            version = (existing[0].version + 1) if existing else 1
        elif any(row.version == version for row in existing):
            raise ValueError(f"versione {version} già presente per la credenziale")
        sealed = self.vault.seal(
            plaintext,
            workspace_id=workspace_id,
            provider_id=provider_id,
            credential_id=credential_id,
            version=version,
        )
        row = CredentialSecret(
            workspace_id=workspace_id,
            provider_id=provider_id,
            credential_id=credential_id,
            version=version,
            kek_id=sealed.kek_id,
            dek_wrap_nonce=sealed.dek_wrap_nonce,
            wrapped_dek=sealed.wrapped_dek,
            nonce=sealed.nonce,
            ciphertext=sealed.ciphertext,
        )
        self.session.add(row)
        credential.secret_version = version
        self.session.flush()
        return row

    def reveal(
        self,
        *,
        workspace_id: str,
        provider_id: str,
        credential_id: str,
        version: int | None = None,
    ) -> str:
        """Decifra l'ultima versione (o quella richiesta) del segreto."""

        self._credential(workspace_id=workspace_id, provider_id=provider_id, credential_id=credential_id)
        rows = self._rows(credential_id)
        if not rows:
            raise LookupError(f"nessun segreto per la credenziale {credential_id}")
        if version is None:
            row = rows[0]
        else:
            match = next((candidate for candidate in rows if candidate.version == version), None)
            if match is None:
                raise LookupError(f"versione {version} inesistente per la credenziale")
            row = match
        return self.vault.unseal(
            self._sealed(row),
            workspace_id=row.workspace_id,
            provider_id=row.provider_id,
            credential_id=row.credential_id,
            version=row.version,
        )

    def rotate_secret(
        self,
        *,
        workspace_id: str,
        provider_id: str,
        credential_id: str,
        new_plaintext: str,
    ) -> int:
        """Crea una nuova versione del segreto; ritorna il numero di versione."""

        row = self.store(
            workspace_id=workspace_id,
            provider_id=provider_id,
            credential_id=credential_id,
            plaintext=new_plaintext,
            version=None,
        )
        return row.version

    def delete(self, credential_id: str) -> int:
        rows = self._rows(credential_id)
        for row in rows:
            self.session.delete(row)
        self.session.flush()
        return len(rows)

    # ------------------------------------------------------------------ rotazione KEK
    def rewrap_all(self) -> int:
        """Ri-incapsula la DEK di tutti i segreti con la KEK attiva del vault."""

        rows = list(self.session.scalars(select(CredentialSecret)))
        for row in rows:
            rewrapped = self.vault.rewrap(
                self._sealed(row),
                workspace_id=row.workspace_id,
                provider_id=row.provider_id,
                credential_id=row.credential_id,
                version=row.version,
            )
            row.kek_id = rewrapped.kek_id
            row.dek_wrap_nonce = rewrapped.dek_wrap_nonce
            row.wrapped_dek = rewrapped.wrapped_dek
            row.nonce = rewrapped.nonce
            row.ciphertext = rewrapped.ciphertext
        self.session.flush()
        return len(rows)

    def rotate_kek(self) -> str:
        """Rotazione completa: nuova KEK, rewrap di tutte le DEK, ritiro vecchia."""

        old_kek_id = self.vault.prepare_kek_rotation()
        self.rewrap_all()
        self.vault.finish_kek_rotation(old_kek_id)
        new_kek_id = self.vault.active_kek_id
        if new_kek_id is None:  # pragma: no cover - difensivo
            raise RuntimeError("KEK attiva assente dopo la rotazione")
        return new_kek_id


__all__ = ["CredentialSecretRepository"]
