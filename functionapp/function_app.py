"""Azure Functions entry point: run tender ingestion every hour.

Deployed as the root of the Function App package (see .github/workflows/deploy.yml).
All logic lives in tender_bid_agent.ingestion; this file only wires Azure to it.
"""

import logging
import os
from datetime import UTC, datetime

import azure.functions as func
from azure.identity import ManagedIdentityCredential

from tender_bid_agent.ingestion.blob_storage import blob_stores_for_account
from tender_bid_agent.ingestion.client import FindATenderClient, build_http_client
from tender_bid_agent.ingestion.pipeline import run_incremental

app = func.FunctionApp()


# NCRONTAB: sec min hour day month weekday, in UTC -> minute 0 of every hour.
@app.timer_trigger(schedule="0 0 * * * *", arg_name="timer")
def hourly_ingestion(timer: func.TimerRequest) -> None:
    stores = blob_stores_for_account(
        os.environ["TENDERBID_STORAGE_ACCOUNT_URL"],  # set by infra/main.bicep
        ManagedIdentityCredential(),  # the Function's own identity, no password
    )
    with build_http_client() as http:
        result = run_incremental(FindATenderClient(http), stores, now=datetime.now(UTC))

    logging.info(
        "%d notices checked, %d insurance tenders saved, %d quarantined (late run: %s)",
        result.releases_seen,
        result.insurance_saved,
        result.quarantined,
        timer.past_due,
    )
