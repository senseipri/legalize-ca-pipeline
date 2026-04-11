"""Debug script: inspect actual CiviX API response structure."""
import requests
from lxml import etree

CONTENT_URL = "https://www.bclaws.gov.bc.ca/civix/content/complete/statreg"

session = requests.Session()
session.headers.update({"User-Agent": "legalize-ca-pipeline/0.1"})

# Step 1: Get top-level dirs
print("=== Top-level directory ===")
resp = session.get(f"{CONTENT_URL}/")
print(f"Status: {resp.status_code}")
print(f"First 2000 chars of response:\n{resp.text[:2000]}")

root = etree.fromstring(resp.content)
print(f"\nRoot tag: {root.tag}")
print(f"Children tags: {[c.tag for c in root[:5]]}")

# Show first dir entry in detail
print("\n=== First directory entry (full XML) ===")
first_dir = root[0] if len(root) > 0 else None
if first_dir is not None:
    print(etree.tostring(first_dir, pretty_print=True).decode())

    # Get its ID
    doc_id = ""
    for child in first_dir:
        local = etree.QName(child).localname if isinstance(child.tag, str) else child.tag
        if "ID" in local.upper():
            doc_id = (child.text or "").strip()
            print(f"Found ID field '{local}': {doc_id}")

    # Step 2: Get contents of first letter directory
    if doc_id:
        print(f"\n=== Contents of first directory ({doc_id}) ===")
        resp2 = session.get(f"{CONTENT_URL}/{doc_id}/")
        print(f"Status: {resp2.status_code}")
        print(f"First 3000 chars:\n{resp2.text[:3000]}")

        root2 = etree.fromstring(resp2.content)
        print(f"\nRoot tag: {root2.tag}")
        print(f"Num children: {len(root2)}")
        if len(root2) > 0:
            print(f"\n=== First entry in letter dir ===")
            print(etree.tostring(root2[0], pretty_print=True).decode())
            print(f"\n=== Second entry ===")
            if len(root2) > 1:
                print(etree.tostring(root2[1], pretty_print=True).decode())
