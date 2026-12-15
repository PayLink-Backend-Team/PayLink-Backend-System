# Quality Analysis

Based on reading the code and on the automated tests. No load test or failure drill on the Docker stack has been run.

## Performance

- Target (NFR-02 and the brief): 100 payments per second for one minute. **Not measured.**
- No database lock is held while the biller is called.
- A payment request still waits for the biller, up to the 10 second timeout, so slow billers occupy API worker threads.
- Notifications and status inquiries do not add to request time.

## Availability

- If RabbitMQ is down, payments continue and events stay in the outbox.
- If an SMS or push provider is down, the payment still completes; delivery is retried three times (tested, Hard Case 5).
- If a biller times out, the payment becomes `UNKNOWN`, funds stay held, and inquiries follow after 1, 5 and 15 minutes.
- API, database, broker and each worker run as single instances, so each is a point of failure.
- There is no circuit breaker between billers.
- Running two notification workers could send a message twice.

## Modifiability

- A new biller needs an adapter, one factory registration and configuration.
- The ElectroCo v2 change (branch `feature/electroco-v2`) left payment processing unchanged.
- Fee types and fraud rules are added as new strategy or handler classes.
- Modules share one database, so a schema change can affect several of them (ADR-005).

## Next steps

1. Run a load test for the 100 payments per second target.
2. Test one biller outage while paying the others.
3. Add health checks for the two new workers.
