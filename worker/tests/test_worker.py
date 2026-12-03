"""Tests unitaires du worker : AWS est simulé par moto, Floci n'est pas nécessaire."""

import hashlib
import json
import os
import sys
from datetime import datetime
from unittest.mock import Mock

import boto3
import pytest
from moto import mock_aws

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.pop("AWS_ENDPOINT_URL", None)
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")

import worker  # noqa: E402


@pytest.fixture
def aws_env():
    with mock_aws():
        s3, sqs = boto3.client("s3"), boto3.client("sqs")
        s3.create_bucket(Bucket="uploads")
        url = sqs.create_queue(QueueName="jobs")["QueueUrl"]
        boto3.client("dynamodb").create_table(
            TableName="results",
            KeySchema=[{"AttributeName": "job_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "job_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        table = boto3.resource("dynamodb").Table("results")
        yield s3, sqs, url, table


def send_and_receive(sqs, url, body):
    sqs.send_message(QueueUrl=url, MessageBody=body)
    return sqs.receive_message(QueueUrl=url)["Messages"][0]


def test_compute_stats():
    data = b"un deux trois\nquatre\n"
    assert worker.compute_stats(data) == {
        "lines": 2, "words": 4, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
    }


def test_compute_stats_binary_does_not_crash():
    data = bytes(range(256))
    text = data.decode("utf-8", errors="replace")
    assert worker.compute_stats(data) == {
        "lines": len(text.splitlines()),
        "words": len(text.split()),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def test_valid_message_gives_done(aws_env):
    s3, sqs, url, table = aws_env
    s3.put_object(Bucket="uploads", Key="j1/a.txt", Body=b"a b\nc\n")
    msg = send_and_receive(
        sqs,
        url,
        json.dumps({
            "job_id": "j1",
            "bucket": "uploads",
            "key": "j1/a.txt",
            "submitted_at": "2026-12-03T10:15:00+00:00",
        }),
    )
    worker.handle(msg, sqs, url, s3, table)
    item = table.get_item(Key={"job_id": "j1"})["Item"]
    assert item["status"] == "DONE"
    assert (item["lines"], item["words"], item["bytes"]) == (2, 3, 6)
    assert item["filename"] == "a.txt"
    assert item["submitted_at"] == "2026-12-03T10:15:00+00:00"
    assert item["sha256"] == hashlib.sha256(b"a b\nc\n").hexdigest()
    datetime.fromisoformat(item["processed_at"])
    # le message a été supprimé de la queue
    attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
    assert attrs["ApproximateNumberOfMessages"] == "0"
    assert attrs["ApproximateNumberOfMessagesNotVisible"] == "0"


def test_missing_object_gives_failed(aws_env):
    s3, sqs, url, table = aws_env
    msg = send_and_receive(
        sqs,
        url,
        json.dumps({
            "job_id": "j2",
            "bucket": "uploads",
            "key": "j2/absent",
            "submitted_at": "2026-12-03T10:15:00+00:00",
        }),
    )
    worker.handle(msg, sqs, url, s3, table)
    item = table.get_item(Key={"job_id": "j2"})["Item"]
    assert item["status"] == "FAILED"
    assert "introuvable" in item["error"]
    assert item["filename"] == "absent"
    assert item["submitted_at"] == "2026-12-03T10:15:00+00:00"
    attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
    assert attrs["ApproximateNumberOfMessages"] == "0"


def test_invalid_json_is_retried_not_crashing(aws_env):
    s3, sqs, url, table = aws_env
    msg = send_and_receive(sqs, url, "ceci n'est pas du JSON")
    with pytest.raises(json.JSONDecodeError):
        worker.process(msg["Body"], s3, table)
    worker.handle(msg, sqs, url, s3, table)  # ne doit pas lever d'exception
    # visibilité remise à 0 : le message est immédiatement re-livrable (puis DLQ)
    again = sqs.receive_message(QueueUrl=url)["Messages"]
    assert again[0]["Body"] == "ceci n'est pas du JSON"


def test_main_long_polls_and_handles_received_batch(monkeypatch):
    received = [
        {"ReceiptHandle": "receipt-1", "Body": "first"},
        {"ReceiptHandle": "receipt-2", "Body": "second"},
    ]
    sqs = Mock()
    sqs.receive_message.return_value = {"Messages": received}
    s3 = object()
    table = object()
    table_resource = Mock()
    table_resource.Table.return_value = table
    calls = []

    def record_handle(*args):
        calls.append(args)
        worker.running = len(calls) < len(received)

    aws_mock = Mock(side_effect=[sqs, s3, table_resource])
    monkeypatch.setattr(worker.signal, "signal", Mock())
    monkeypatch.setattr(worker, "start_http_server", Mock())
    monkeypatch.setattr(worker, "aws", aws_mock)
    monkeypatch.setattr(worker, "get_queue_url", Mock(return_value="queue-url"))
    monkeypatch.setattr(worker, "handle", Mock(side_effect=record_handle))
    worker.running = True

    worker.main()

    sqs.receive_message.assert_called_once_with(
        QueueUrl="queue-url",
        WaitTimeSeconds=10,
        MaxNumberOfMessages=5,
    )
    assert [args[0] for args in calls] == received


def test_sigterm_stops_loop():
    worker.running = True
    worker.stop(15, None)
    assert worker.running is False
