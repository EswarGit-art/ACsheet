# Phase 4.3 – Backup and Recovery Plan

## Scope

This plan covers staging and production backup/recovery safety. No restore or
backup operation is performed here.

## Supabase backup options

Depending on the selected Supabase plan, use one or more of:

- Supabase project backups
- Point-in-Time Recovery
- A read-only schema export
- A controlled database dump for approved disaster recovery

Availability and retention are plan-dependent and must be verified in the live
Supabase dashboard.

## Point-in-Time Recovery

Before migration 010:

1. Confirm that PITR is enabled for the production project.
2. Record the earliest and latest recoverable timestamp.
3. Confirm the storage retention window covers the migration.
4. Confirm the authorized operator can initiate a recovery.
5. Document a recovery point and responsible approver.

No PITR state should be assumed from documentation alone.

## Backup retention

Define retention based on the actual Supabase plan:

- Backup frequency
- Retention period
- Encryption and access controls
- Restore test requirements
- Responsibility for backup monitoring
- Time required to select and start a recovery

## Restore procedure

1. Stop application writes to the database.
2. Confirm the incident and recovery target.
3. Obtain explicit operator approval.
4. Identify the most recent valid recovery point.
5. Restore to a separate project or approved recovery target.
6. Run read-only recovery verification.
7. Verify RLS, migration objects and business row counts.
8. Reconnect applications only after the restored identity is confirmed.

Do not restore directly over a running production project unless Supabase and
the business owner explicitly approve the recovery procedure.

## Recovery verification

Verify:

- Required table names and columns
- RLS status
- Migration 010 policies and triggers
- Inventory and stock consistency
- Quotation, order and customer row counts
- Business settings values
- Application database URL

## Staging recovery

Staging recovery tests may use temporary staging records. Never copy production
customer data, quotations or payment information into staging.

## Production rollback limitations

Migration 010 does not repair existing data. Rolling it back may require
manual object restoration and historical stock reconciliation.

If trigger synchronization created test or live movement state, rollback must
not blindly restore stock values. Recovery evidence and approved restoration
procedures are required.

## Go/No-Go evidence

Migration 010 remains NO-GO until:

- The production backup/PITR method is verified.
- A restore procedure is approved.
- Staging migration and rollback tests pass.
- Recovery responsibility is assigned.
