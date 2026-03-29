"""
Etsy Listing Uploader
Uploads digital product listings to Etsy via the v3 API.
Requires API key to be active (pending Etsy approval).

Usage:
    python3 etsy_uploader.py --check    # test API connection
    python3 etsy_uploader.py --upload   # upload all listings
"""

import os
import json
import argparse
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

API_KEY = os.getenv("ETSY_API_KEY")
BASE_URL = "https://openapi.etsy.com/v3"

CATALOG_PATH = Path(__file__).parent.parent / "products" / "product_catalog.json"


def get_headers():
    return {
        "x-api-key": API_KEY,
        "Content-Type": "application/json",
    }


def check_connection():
    """Test API connection and get shop info."""
    print(f"Testing Etsy API connection...")
    print(f"API Key: {API_KEY[:8]}...{API_KEY[-4:]}")

    # Ping the API
    resp = requests.get(
        f"{BASE_URL}/application/openapi-ping",
        headers=get_headers()
    )
    print(f"Ping status: {resp.status_code}")
    if resp.status_code == 200:
        print("✅ API connection successful!")
    else:
        print(f"❌ API error: {resp.text}")
        return False

    # Try to get user info (requires OAuth for full access)
    resp2 = requests.get(
        f"{BASE_URL}/application/listings/active",
        headers=get_headers(),
        params={"limit": 1}
    )
    print(f"Listings endpoint: {resp2.status_code}")
    print(resp2.text[:300])
    return resp.status_code == 200


def get_shop_id():
    """Get the shop ID for the authenticated user."""
    # This requires OAuth token — placeholder for now
    # Once OAuth is set up, this will return the actual shop ID
    resp = requests.get(
        f"{BASE_URL}/application/users/me",
        headers=get_headers()
    )
    if resp.status_code == 200:
        data = resp.json()
        return data.get("shop_id")
    return None


def create_draft_listing(shop_id: str, product: dict) -> dict:
    """Create a draft listing on Etsy."""
    payload = {
        "quantity": 999,
        "title": product["title"][:140],  # Etsy limit
        "description": product["description"],
        "price": product["price"],
        "who_made": "i_did",
        "when_made": "made_to_order",
        "taxonomy_id": 2078,  # Templates & Guides
        "type": "download",
        "is_digital": True,
        "tags": product["tags"][:13],  # Etsy max 13 tags
        "state": "draft",
        "shipping_profile_id": None,
    }

    resp = requests.post(
        f"{BASE_URL}/application/shops/{shop_id}/listings",
        headers=get_headers(),
        json=payload
    )

    if resp.status_code in [200, 201]:
        listing = resp.json()
        print(f"✅ Created draft: {product['title'][:50]}... (ID: {listing.get('listing_id')})")
        return listing
    else:
        print(f"❌ Failed to create listing: {resp.status_code} - {resp.text[:200]}")
        return {}


def upload_all_listings():
    """Upload all products from catalog as draft listings."""
    with open(CATALOG_PATH) as f:
        products = json.load(f)

    shop_id = get_shop_id()
    if not shop_id:
        print("⚠️  Could not get shop ID — API may still be pending activation.")
        print("    Once your API key is approved, run this script again.")
        print()
        print("Preview of listings that will be uploaded:")
        for p in products:
            print(f"  • {p['title'][:70]}... @ ${p['price']}")
        return

    print(f"Shop ID: {shop_id}")
    print(f"Uploading {len(products)} listings...\n")

    results = []
    for product in products:
        listing = create_draft_listing(shop_id, product)
        if listing:
            results.append({
                "id": product["id"],
                "listing_id": listing.get("listing_id"),
                "title": product["title"][:60],
                "price": product["price"],
                "status": "draft"
            })

    # Save results
    results_path = Path(__file__).parent.parent / "output" / "uploaded_listings.json"
    with open(results_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n✅ Done! {len(results)} listings created as drafts.")
    print(f"Results saved to: {results_path}")
    print("\nNext steps:")
    print("1. Go to your Etsy shop manager")
    print("2. Review each draft listing")
    print("3. Add product images/mockups")
    print("4. Publish!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Test API connection")
    parser.add_argument("--upload", action="store_true", help="Upload all listings")
    parser.add_argument("--preview", action="store_true", help="Preview listings without uploading")
    args = parser.parse_args()

    if args.check:
        check_connection()
    elif args.upload:
        upload_all_listings()
    elif args.preview:
        with open(CATALOG_PATH) as f:
            products = json.load(f)
        print(f"\n📦 {len(products)} products ready to upload:\n")
        for p in products:
            print(f"  💰 ${p['price']:5.2f}  {p['title'][:70]}")
        total = sum(p['price'] for p in products)
        print(f"\nTotal catalog value: ${total:.2f}")
        print(f"If each sells 10x/month: ${total*10:.0f}/month")
        print(f"If each sells 50x/month: ${total*50:.0f}/month")
    else:
        parser.print_help()
