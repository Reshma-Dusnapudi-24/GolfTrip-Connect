# Threat model (PoC)

No independent security review has been done. This lists what the PoC defends against and what production still needs.

| Threat | Control | Evidence |
|---|---|---|
| Someone opens another trip or guesses an ID | Every endpoint checks a trip permission; "missing" and "not yours" both return 403 | `tests/e2e/test_access.py`, `test_trip_api_object_security.py` |
| A golfer sees another golfer's money | Separate personal and whole-trip views, each with its own permission | `test_a_player_never_sees_another_players_money` |
| A spectator learns who people are, or sees travel, notes or money | Spectators get only the trip name and the leaderboard, with names shortened to "Olivia H."; no full names, emails or IDs. Whether BR-14 allows short names needs client confirmation | `test_spectators_see_results_and_nothing_that_identifies_anyone` |
| A private note leaks | Notes for organizers are left out of group results, summaries and recap facts; reasons from fewer than three people are hidden | `test_private_notes_never_reach_the_group`, `test_small_cohorts_are_suppressed` |
| A stolen session | The refresh token is in an HttpOnly, SameSite=Strict cookie, stored hashed, and ends on sign-out; the access token is never written to browser storage | `test_the_session_is_out_of_reach_of_scripts_and_ends_on_sign_out` |
| Password guessing | Sign-in is throttled per account | `test_login_is_throttled_per_account` |
| Script injection | React escapes all user text | `test_user_text_is_never_run_as_code` |
| Rewriting history | Append-only triggers, hash-chained audit | `test_history_tables_refuse_truncate`, `test_audit_is_append_only_and_tamper_evident` |
| Approving your own payment | Refused while another person could decide | `test_nobody_approves_their_own_payment_to_someone_else` |
| Card or bank numbers stored | Refused in payment text fields; proof is encrypted | `test_payment_credentials_are_refused` |
| Spreadsheet formulas in exports | Escaped | `test_exports_are_formula_safe` |
| Harmful image files | Type, size and pixel limits; every photo is re-encoded, which removes location data | `test_photos_are_cleaned_and_permissioned` |
| AI invents a result | Generated claims are removed; people approve | `test_ungrounded_output_is_replaced_by_the_template` |

## Needed before production
1. An independent security review and penetration test.
2. A database role for the application that does not own the tables. The current role could drop the triggers.
3. Disk or database encryption. Only payment proof is encrypted by the application.
4. Managed secrets, including `FINANCE_ENCRYPTION_KEY`, with a rotation plan.
5. HTTPS and security headers such as Content-Security-Policy at the edge.
6. Shared sign-in throttling. It is held in one process today.
7. Monitoring that receives the alert log lines, and scheduled backups.
8. Password reset and account deletion, which the PoC does not include.
