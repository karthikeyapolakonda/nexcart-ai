"""Authoritative NexCart store policy & help-center knowledge base for grounded RAG."""

POLICY_DOCUMENTS: list[dict] = [
    {
        "doc_key": "shipping_delivery",
        "title": "Shipping & Delivery Policy",
        "section": "Standard & Express Shipping",
        "metadata": {"topic": "shipping", "effective": "2026-01-01"},
        "content": (
            "NexCart ships across all serviceable Indian pin codes within 24 business hours of order confirmation. "
            "Standard Delivery takes 3 to 5 business days and is FREE on all orders of ₹999 or above; orders below ₹999 incur a flat ₹99 shipping fee. "
            "Express Air Delivery is available in metro cities (Bengaluru, Mumbai, Delhi NCR, Hyderabad, Chennai, Pune, Kolkata) in 1 to 2 business days for ₹199. "
            "Once shipped, tracking moves through pending -> processing -> shipped -> delivered in your NexCart Account Orders page."
        ),
    },
    {
        "doc_key": "shipping_delivery",
        "title": "Shipping & Delivery Policy",
        "section": "Delayed or Damaged Shipments",
        "metadata": {"topic": "shipping", "effective": "2026-01-01"},
        "content": (
            "If an order remains in processing for more than 48 business hours or arrives with visible transit damage, "
            "please report it within 48 hours of delivery with photos of the outer box and item serial label. "
            "NexCart prioritizes replacement dispatch at zero additional shipping cost for verified damaged deliveries."
        ),
    },
    {
        "doc_key": "returns_refunds",
        "title": "Returns, Replacements & Refunds",
        "section": "14-Day Return Window",
        "metadata": {"topic": "returns", "effective": "2026-01-01"},
        "content": (
            "Most NexCart products qualify for hassle-free returns or replacements within 14 calendar days of delivery. "
            "Items must be unused, in original packaging, and include all manuals, cables, chargers, and accessories. "
            "Hygiene-sensitive accessories (opened in-ear silicone tips) and custom-configured bundles are eligible for replacement only in case of manufacturing defects."
        ),
    },
    {
        "doc_key": "returns_refunds",
        "title": "Returns, Replacements & Refunds",
        "section": "Refund Timelines",
        "metadata": {"topic": "refunds", "effective": "2026-01-01"},
        "content": (
            "After our warehouse completes quality inspection (usually within 2 business days of pickup), refunds are initiated automatically to the original payment method. "
            "UPI and wallet refunds settle in 1 to 3 business days; debit/credit card and net banking refunds reflect in 5 to 7 business days. "
            "For instant store credit refunds, processing completes within 24 hours."
        ),
    },
    {
        "doc_key": "warranty_support",
        "title": "Warranty & Technical Support",
        "section": "Standard Manufacturer Warranty",
        "metadata": {"topic": "warranty", "effective": "2026-01-01"},
        "content": (
            "All NexCart Electronics, Audio gear, and Workspace hardware carry a minimum 1-year limited manufacturer warranty covering internal hardware defects, battery failure under normal use, and controller malfunctions. "
            "Ergonomic office chairs and standing desk frames carry a 3-year structural and gas-lift warranty. "
            "Physical drop damage, liquid spills, and unauthorized modifications are excluded from standard warranty coverage."
        ),
    },
    {
        "doc_key": "warranty_support",
        "title": "Warranty & Technical Support",
        "section": "NexCart Care Extended Protection",
        "metadata": {"topic": "warranty", "effective": "2026-01-01"},
        "content": (
            "Premium Electronics and Audio products support optional 2-year NexCart Care protection, adding surge protection, priority repair pickup, and one accidental-damage replacement with a minimal service fee. "
            "Keep your digital invoice from the Orders page for warranty claims—no paper receipt is required."
        ),
    },
    {
        "doc_key": "payments_security",
        "title": "Payments & Checkout Security",
        "section": "Supported Methods & Simulation Mode",
        "metadata": {"topic": "payments", "effective": "2026-01-01"},
        "content": (
            "This storefront demo currently runs a secure Mock Payment Gateway with success and failure simulation so you can test atomic order creation, row-locked stock deduction, and rollback behavior safely. "
            "Production gateway support for Razorpay (UPI, Cards, Net Banking, Wallets) is architected directly in the payment module. "
            "All checkout totals are strictly verified server-side using Decimal arithmetic against live catalog prices to prevent client-side price tampering."
        ),
    },
    {
        "doc_key": "payments_security",
        "title": "Payments & Checkout Security",
        "section": "Failed Payments & Duplicate Charges",
        "metadata": {"topic": "payments", "effective": "2026-01-01"},
        "content": (
            "If a payment fails during checkout, the entire database transaction rolls back automatically: no order is confirmed, your cart stays intact, and product inventory is never reduced. "
            "If a bank temporarily debits an amount on a failed transaction, banks auto-reverse it within 3 to 5 business days."
        ),
    },
    {
        "doc_key": "order_cancellation",
        "title": "Order Cancellation Policy",
        "section": "When You Can Cancel",
        "metadata": {"topic": "cancellation", "effective": "2026-01-01"},
        "content": (
            "You can cancel an order directly from your Account Orders page—or by asking the NexCart AI Copilot—ONLY while its shipping status is 'pending'. "
            "Once an order moves to 'processing', 'shipped', or 'delivered', it can no longer be cancelled and must follow the 14-day return process after delivery. "
            "Cancelled orders immediately update both order status and shipping status to 'cancelled'."
        ),
    },
    {
        "doc_key": "loyalty_bundles",
        "title": "Smart Shopping & Budget Bundles",
        "section": "Recommended Setups & Discounts",
        "metadata": {"topic": "bundles", "effective": "2026-01-01"},
        "content": (
            "NexCart helps shoppers assemble practical bundles—such as a Work-From-Home Desk Setup, Travel Audio Kit, or Home Fitness Starter Pack—using live stock and pricing. "
            "Orders above ₹999 automatically qualify for Free Standard Shipping. "
            "For budget planning, ask the AI Copilot for a bundle under your target INR budget and it will optimize product compatibility while staying within stock and price caps."
        ),
    },
    {
        "doc_key": "ergonomics_care",
        "title": "Product Care, Ergonomics & Audio Guide",
        "section": "Desk Ergonomics Tips",
        "metadata": {"topic": "care", "effective": "2026-01-01"},
        "content": (
            "For long coding or remote work sessions (6+ hours daily), pair a lumbar-support mesh chair with a monitor light bar or adjustable laptop stand to keep screen tops at eye level. "
            "Mechanical keyboards with tactile or silent linear switches reduce finger fatigue, and a large stitched desk mat protects wooden desks while damping keyboard acoustics."
        ),
    },
    {
        "doc_key": "ergonomics_care",
        "title": "Product Care, Ergonomics & Audio Guide",
        "section": "Battery & Electronics Care",
        "metadata": {"topic": "care", "effective": "2026-01-01"},
        "content": (
            "To extend lithium-ion battery longevity on headphones, earbuds, and portable speakers, avoid storing them fully depleted and keep charging between 20% and 80% when used at a desk. "
            "Use certified GaN USB-C PD chargers rather than unbranded adapters to protect laptops, phones, and tablets from voltage spikes."
        ),
    },
    {
        "doc_key": "account_privacy",
        "title": "Account Security & AI Privacy",
        "section": "Data Isolation & Authentication",
        "metadata": {"topic": "privacy", "effective": "2026-01-01"},
        "content": (
            "NexCart secures user sessions with HttpOnly JWT access cookies and revocable refresh tokens backed by PostgreSQL. "
            "The AI Shopping Copilot strictly enforces per-user SQL scoping: it can only read or modify the authenticated user's own cart, orders, and cancellation requests. "
            "Prompt-injection attempts, SQL injection strings, and cross-account access requests are blocked automatically by input guardrails and logged for admin review."
        ),
    },
]
