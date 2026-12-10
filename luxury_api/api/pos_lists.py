from collections import defaultdict
from datetime import datetime

import frappe
from frappe.utils import today

OPENING_FIELDS = [
	"name",
	"pos_profile",
	"company",
	"user",
	"posting_date",
	"period_start_date",
	"status",
	"docstatus",
	"pos_closing_entry",
]

CLOSING_FIELDS = [
	"name",
	"pos_profile",
	"company",
	"user",
	"pos_opening_entry",
	"posting_date",
	"period_start_date",
	"period_end_date",
	"status",
	"docstatus",
	"grand_total",
	"net_total",
	"total_quantity",
]

OPENING_DETAIL_FIELDS = ["mode_of_payment", "opening_amount"]

CLOSING_DETAIL_FIELDS = [
	"mode_of_payment",
	"opening_amount",
	"expected_amount",
	"closing_amount",
	"difference",
]

DATE_FIELDS = ("posting_date", "period_start_date", "period_end_date")


@frappe.whitelist(allow_guest=False, methods=["GET"])
def get_pos_day_list(
	date: str | None = None,
	pos_profile: str | None = None,
	company: str | None = None,
	user: str | None = None,
):
	"""Return the POS Opening and POS Closing Entries posted on one day (default: today)."""
	date = _clean(date) or today()
	try:
		datetime.strptime(date, "%Y-%m-%d")
	except ValueError:
		frappe.local.response.http_status_code = 400
		return {"success": False, "message": "Invalid date format. Use YYYY-MM-DD."}

	raw_filters = {"pos_profile": pos_profile, "company": company, "user": user}
	applied_filters = {key: _clean(value) for key, value in raw_filters.items() if _clean(value)}
	filters = _build_filters(date, applied_filters)

	try:
		openings = _fetch_openings(filters)
		closings = _fetch_closings(filters)
	except Exception as e:
		frappe.log_error(title="pos_lists.get_pos_day_list", message=frappe.get_traceback())
		frappe.local.response.http_status_code = 500
		return {"success": False, "message": str(e)}

	return {
		"success": True,
		"date": date,
		"filters": applied_filters,
		"opening_count": len(openings),
		"closing_count": len(closings),
		"openings": openings,
		"closings": closings,
	}


def _clean(value):
	"""Strip spaces and one pair of surrounding quotes, so pos_profile='Lux Pos Profile 2' works."""
	if not value:
		return None
	value = value.strip()
	if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
		value = value[1:-1].strip()
	return value or None


def _build_filters(date, applied_filters):
	filters = [["posting_date", "=", date], ["docstatus", "!=", 2]]
	filters.extend([field, "=", value] for field, value in applied_filters.items())
	return filters


def _fetch_openings(filters):
	return _fetch_entries(
		"POS Opening Entry",
		OPENING_FIELDS,
		filters,
		child_doctype="POS Opening Entry Detail",
		child_fields=OPENING_DETAIL_FIELDS,
		child_key="balance_details",
	)


def _fetch_closings(filters):
	return _fetch_entries(
		"POS Closing Entry",
		CLOSING_FIELDS,
		filters,
		child_doctype="POS Closing Entry Detail",
		child_fields=CLOSING_DETAIL_FIELDS,
		child_key="payment_reconciliation",
	)


def _fetch_entries(doctype, fields, filters, child_doctype, child_fields, child_key):
	entries = frappe.get_list(doctype, filters=filters, fields=fields, order_by="period_start_date desc")
	child_map = _fetch_child_map(child_doctype, child_key, [e.name for e in entries], child_fields)

	for entry in entries:
		entry["doctype"] = doctype
		for field in DATE_FIELDS:
			if field in entry:
				entry[field] = str(entry[field]) if entry[field] else None
		entry[child_key] = child_map.get(entry.name, [])
	return entries


def _fetch_child_map(child_doctype, parentfield, parent_names, fields):
	if not parent_names:
		return {}

	rows = frappe.get_all(
		child_doctype,
		filters={"parent": ["in", parent_names], "parentfield": parentfield},
		fields=["parent", *fields],
		order_by="idx asc",
	)
	child_map = defaultdict(list)
	for row in rows:
		child_map[row.pop("parent")].append(row)
	return child_map
