import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("TABLE_NAME", "Tasks"))

VALID_STATUS = {"pending", "in-progress", "completed"}


class DecimalEncoder(json.JSONEncoder):
    """DynamoDB returns numbers as Decimal; convert them for JSON."""
    def default(self, o):
        if isinstance(o, Decimal):
            return int(o) if o % 1 == 0 else float(o)
        return super().default(o)


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body, cls=DecimalEncoder),
    }


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_body(event):
    try:
        body = json.loads(event.get("body") or "{}")
        if not isinstance(body, dict):
            raise ValueError
        return body, None
    except (ValueError, TypeError):
        return None, response(400, {"error": "Request body must be valid JSON object"})


def lambda_handler(event, context):
    print("EVENT:", json.dumps(event))  # visible in CloudWatch Logs
    method = event.get("httpMethod")
    task_id = (event.get("pathParameters") or {}).get("id")

    try:
        if method == "POST" and not task_id:
            return create_task(event)
        if method == "GET" and not task_id:
            return list_tasks()
        if method == "GET" and task_id:
            return get_task(task_id)
        if method == "PUT" and task_id:
            return update_task(task_id, event)
        if method == "DELETE" and task_id:
            return delete_task(task_id)
        return response(405, {"error": f"Method {method} not allowed on this path"})
    except Exception as e:
        print("ERROR:", repr(e))
        return response(500, {"error": "Internal server error"})


def create_task(event):
    body, err = parse_body(event)
    if err:
        return err
    title = str(body.get("title", "")).strip()
    if not title:
        return response(400, {"error": "title is required"})
    status = body.get("status", "pending")
    if status not in VALID_STATUS:
        return response(400, {"error": f"status must be one of {sorted(VALID_STATUS)}"})

    item = {
        "taskId": str(uuid.uuid4()),
        "title": title,
        "description": body.get("description", ""),
        "status": status,
        "createdAt": now(),
        "updatedAt": now(),
    }
    table.put_item(Item=item)
    return response(201, item)


def list_tasks():
    result = table.scan()
    items = result.get("Items", [])
    while "LastEvaluatedKey" in result:  # handle pagination
        result = table.scan(ExclusiveStartKey=result["LastEvaluatedKey"])
        items.extend(result.get("Items", []))
    return response(200, {"count": len(items), "tasks": items})


def get_task(task_id):
    result = table.get_item(Key={"taskId": task_id})
    item = result.get("Item")
    if not item:
        return response(404, {"error": "Task not found"})
    return response(200, item)


def update_task(task_id, event):
    body, err = parse_body(event)
    if err:
        return err
    updates = {k: body[k] for k in ("title", "description", "status") if k in body}
    if not updates:
        return response(400, {"error": "Provide at least one of: title, description, status"})
    if "title" in updates and not str(updates["title"]).strip():
        return response(400, {"error": "title cannot be empty"})
    if "status" in updates and updates["status"] not in VALID_STATUS:
        return response(400, {"error": f"status must be one of {sorted(VALID_STATUS)}"})

    updates["updatedAt"] = now()
    names = {f"#{k}": k for k in updates}            # avoids reserved word 'status'
    values = {f":{k}": v for k, v in updates.items()}
    expression = "SET " + ", ".join(f"#{k} = :{k}" for k in updates)

    try:
        result = table.update_item(
            Key={"taskId": task_id},
            UpdateExpression=expression,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ConditionExpression="attribute_exists(taskId)",
            ReturnValues="ALL_NEW",
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return response(404, {"error": "Task not found"})
        raise
    return response(200, result["Attributes"])


def delete_task(task_id):
    try:
        table.delete_item(
            Key={"taskId": task_id},
            ConditionExpression="attribute_exists(taskId)",
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return response(404, {"error": "Task not found"})
        raise
    return response(200, {"message": "Task deleted", "taskId": task_id})
