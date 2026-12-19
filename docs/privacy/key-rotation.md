# Pseudonymisation key: storage and rotation

The key behind `FLAKEGUARD_PSEUDONYM_KEY` is the "additional information" that the ICO and UK GDPR
Art. 4(5) require to be kept separately. Anyone holding both the key and the pseudonymised CI history
can re-identify developers (threat T5, and run 3b of `scripts/privacy_attack_demo.py`), so the key is
the asset to protect.

## Storage

| Do | Don't |
|---|---|
| Keep the key in the organisation's secret store (CI secret, vault, OS keychain) or a git-ignored `.env` on the ingesting host | Commit it, paste it into tickets or chat, or put it in `.env.example` |
| Give it only to the ingestion job | Give it to dashboard users or model trainers: they never need it |
| Store it apart from `outputs/ci_history.csv` (data store D1) | Back it up in the same place as the history |

Ingestion refuses to run without a valid key (at least 256 bits, hex, not the placeholder). Each
output records `key_id`, an 8-character HMAC fingerprint of the key, so data made with different keys
is never mixed. The fingerprint cannot be used to recover the key.

## Generate

```bash
python src/pseudonymise.py --new-key     # 32 random bytes from the OS CSPRNG, as hex
```

## Rotate

Rotate on a schedule (for example yearly), when someone who held the key leaves, and at once if
the key may have been exposed (gitleaks finding, leaked `.env`, compromised host).

1. Generate a new key and store it in the secret store under a new version. Keep the old one
   disabled, not deleted, until step 4.
2. Re-ingest from the source CI system with the new key:
   `python src/ingest_ci.py <export> outputs/` writes new `ci_history.csv`, `ci_features.csv` and a
   `ci_ingest_meta.json` with the new `key_id`.
3. Check that `ci_ingest_meta.json` shows the new `key_id`, that the tests pass, and that no file
   still carries the old `key_id` (`grep -r <old key_id> outputs/`).
4. Delete history pseudonymised with the old key, then destroy the old key. Once it is gone, old
   pseudonyms can no longer be linked to anyone or to the new ones.

Features, model files and the dashboard hold no pseudonyms, so they do not change when the key
rotates; only the history store D1 does. Pseudonyms are not carried across keys on purpose: mapping
old pseudonyms to new ones would need both keys and the raw identities together, which is exactly
the combination rotation is meant to remove.

## If the key leaks

Treat it as a personal data breach: rotate at once (steps 1 to 4), assess whether the pseudonymised
history was also exposed, and decide on ICO notification within 72 hours (UK GDPR Art. 33).
