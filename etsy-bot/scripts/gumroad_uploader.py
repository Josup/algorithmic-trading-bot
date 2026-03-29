"""
Gumroad Product Uploader
Uploads all digital products to Gumroad via the v2 API.

Usage:
    python3 gumroad_uploader.py --check     # test connection
    python3 gumroad_uploader.py --upload    # upload all products
    python3 gumroad_uploader.py --list      # list existing products
"""

import os
import json
import argparse
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

TOKEN = os.getenv("GUMROAD_ACCESS_TOKEN")
BASE_URL = "https://api.gumroad.com/v2"
CATALOG_PATH = Path(__file__).parent.parent / "products" / "product_catalog.json"
OUTPUT_DIR = Path(__file__).parent.parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


def headers():
    return {"Authorization": f"Bearer {TOKEN}"}


def check_connection():
    """Verify token works and show account info."""
    if not TOKEN:
        print("❌ No GUMROAD_ACCESS_TOKEN found in .env")
        print("   Add it to etsy-bot/.env as: GUMROAD_ACCESS_TOKEN=your_token")
        return False

    resp = requests.get(f"{BASE_URL}/user", headers=headers())
    if resp.status_code == 200:
        user = resp.json().get("user", {})
        print(f"✅ Connected to Gumroad!")
        print(f"   Name:  {user.get('name')}")
        print(f"   Email: {user.get('email')}")
        print(f"   URL:   {user.get('profile_url')}")
        return True
    else:
        print(f"❌ Auth failed: {resp.status_code} - {resp.text}")
        return False


def list_products():
    """List all existing Gumroad products."""
    resp = requests.get(f"{BASE_URL}/products", headers=headers())
    if resp.status_code == 200:
        products = resp.json().get("products", [])
        if not products:
            print("No products found.")
            return []
        print(f"\n📦 {len(products)} existing products:\n")
        for p in products:
            published = "✅" if p.get("published") else "📝"
            print(f"  {published} ${p.get('price', 0)/100:.2f}  {p.get('name', '')[:60]}")
            print(f"     URL: {p.get('short_url', '')}")
        return products
    else:
        print(f"❌ Error: {resp.status_code} - {resp.text}")
        return []


def create_product(product: dict) -> dict:
    """Create a single product on Gumroad."""

    # Gumroad price is in cents
    price_cents = int(product["price"] * 100)

    # Build description with proper formatting
    description = product["description"]

    payload = {
        "name": product["title"][:100],  # Gumroad limit
        "price": price_cents,
        "description": description,
        "tags": ",".join(product["tags"][:10]),
        "published": True,
        "is_tiered_membership": False,
    }

    resp = requests.post(
        f"{BASE_URL}/products",
        headers=headers(),
        data=payload  # Gumroad uses form data, not JSON
    )

    if resp.status_code == 201:
        p = resp.json().get("product", {})
        print(f"✅ Created: {product['title'][:55]}...")
        print(f"   URL: {p.get('short_url')} | Price: ${p.get('price', 0)/100:.2f}")
        return p
    else:
        print(f"❌ Failed: {resp.status_code} - {resp.text[:150]}")
        return {}


def upload_all():
    """Upload all products from catalog."""
    if not check_connection():
        return

    with open(CATALOG_PATH) as f:
        products = json.load(f)

    # Check for existing products to avoid duplicates
    existing = list_products()
    existing_names = {p.get("name", "").lower() for p in existing}

    print(f"\n📤 Uploading {len(products)} products to Gumroad...\n")

    results = []
    skipped = 0

    for product in products:
        # Skip if already exists
        if product["title"][:30].lower() in " ".join(existing_names):
            print(f"⏭️  Skipping (exists): {product['title'][:50]}...")
            skipped += 1
            continue

        gum_product = create_product(product)
        if gum_product:
            results.append({
                "id": product["id"],
                "gumroad_id": gum_product.get("id"),
                "name": product["title"][:60],
                "price": product["price"],
                "url": gum_product.get("short_url"),
                "status": "published"
            })

    # Save results
    results_path = OUTPUT_DIR / "gumroad_listings.json"
    with open(results_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n{'='*55}")
    print(f"✅ {len(results)} products uploaded to Gumroad!")
    if skipped:
        print(f"⏭️  {skipped} skipped (already exist)")
    print(f"\n📊 Revenue potential:")
    total = sum(r["price"] for r in results)
    print(f"   10 sales/product/month: ${total*10:.0f}/month")
    print(f"   25 sales/product/month: ${total*25:.0f}/month")
    print(f"   50 sales/product/month: ${total*50:.0f}/month")
    print(f"\n🔗 Check your store: https://app.gumroad.com/products")
    print(f"Results saved: {results_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gumroad Product Uploader")
    parser.add_argument("--check", action="store_true", help="Test API connection")
    parser.add_argument("--upload", action="store_true", help="Upload all products")
    parser.add_argument("--list", action="store_true", help="List existing products")
    args = parser.parse_args()

    if not any(vars(args).values()):
        parser.print_help()
    elif args.check:
        check_connection()
    elif args.list:
        list_products()
    elif args.upload:
        upload_all()
