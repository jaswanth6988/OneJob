# OneJob architecture

The Next.js client calls FastAPI through a same-origin proxy. Authentication issues access and refresh tokens. Candidate preferences, résumé ownership, bookmarks, and application history are scoped by account. The API and application worker share the résumé and screenshot storage volume.

## From source to shortlist

The Celery crawler imports source records into MongoDB. Each connector supplies identity, title, employer, location and application route. The job manager normalizes experience and skills, retains source and freshness fields, and updates a stable posting ID. Full employer-board snapshots also close removed openings. Per-source results are stored in the discovery collection.

The shortlist service applies the candidate's target role, geography, and experience tier, then orders eligible rows by skills shared with the latest active résumé, geographic fit, freshness and a stable ID. Missing experience is an explicit search tier. Search and career chat call the same service. Detailed model-generated analysis is a separate optional operation.

## Application states

Opening an employer URL does not create a submission. A candidate can explicitly record an external application once. Assisted applications require an active résumé and pass preflight before entering the queue. A worker claims each queued attempt once. An ambiguous result after a submit click requires manual review. Dry runs have their own terminal state.

## Operation

The persistent deployment uses MongoDB, Redis, a Celery worker and Beat. Health checks expose catalogue refresh time and storage mode. The optional in-memory demo runs in one API process and has its own labeled records. Setup and verification commands are in the README.
