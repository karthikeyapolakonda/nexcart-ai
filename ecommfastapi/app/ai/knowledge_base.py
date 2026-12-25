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
    {
        "doc_key": "invoices_gst",
        "title": "GST Tax Invoices & Billing",
        "section": "GST Invoices & Business Purchases",
        "metadata": {"topic": "billing", "effective": "2026-01-01"},
        "content": (
            "Every confirmed NexCart order includes a downloadable digital tax invoice displaying itemized INR pricing and order reference details inside your Account Orders page. "
            "Prices listed across the catalog are inclusive of applicable Indian GST taxes. "
            "For B2B GSTIN business invoices, include your registered company name and 15-digit GSTIN via NexCart Support before dispatch; GST invoices cannot be modified once shipped."
        ),
    },
    {
        "doc_key": "payments_cod_emi",
        "title": "Payments & Checkout Security",
        "section": "Cash on Delivery, UPI & EMI Options",
        "metadata": {"topic": "payments", "effective": "2026-01-01"},
        "content": (
            "Cash on Delivery (COD) and No-Cost EMI plans are not currently enabled on the NexCart storefront demo. "
            "All demo checkouts execute through the built-in Mock Payment Gateway supporting instant success and failure simulation so shoppers can test atomic order creation safely. "
            "Production gateway architecture supports UPI, credit/debit cards, net banking, and digital wallets via Razorpay."
        ),
    },
    {
        "doc_key": "shipping_international",
        "title": "Shipping & Delivery Policy",
        "section": "Pin-Code Serviceability & International Shipping",
        "metadata": {"topic": "shipping", "effective": "2026-01-01"},
        "content": (
            "NexCart currently ships exclusively within India to serviceable pin codes across all states and union territories; international shipping and overseas freight forwarding are not offered. "
            "We cannot deliver to P.O. boxes, military APO addresses, or freight drop stations—please supply a complete residential or office street address with a 6-digit Indian pin code and reachable phone contact."
        ),
    },
    {
        "doc_key": "returns_size_exchange",
        "title": "Returns, Replacements & Refunds",
        "section": "Pickup Scheduling & Size Exchanges",
        "metadata": {"topic": "returns", "effective": "2026-01-01"},
        "content": (
            "Once a return request is approved within the 14-day window, reverse courier pickup is scheduled within 24 to 48 business hours at no cost for defective items or ₹49 for preference returns. "
            "For footwear (running shoes, sneakers, cleats) and cricket protective gear, unused size exchanges are supported within 14 days subject to replacement size stock. "
            "Pack items in the original brand box with tags intact before handing over to the pickup agent."
        ),
    },
    {
        "doc_key": "warranty_doa_claims",
        "title": "Warranty & Technical Support",
        "section": "Dead-on-Arrival 48-Hour Swap & Claim Steps",
        "metadata": {"topic": "warranty", "effective": "2026-01-01"},
        "content": (
            "If an electronics, audio, or smart-home item is dead on arrival (DOA) or fails to power on within 48 hours of delivery, NexCart authorizes a priority replacement swap instead of a repair wait. "
            "To submit a warranty claim: (1) locate your order ID on the Orders page, (2) attach a short video or photo showing the fault and serial label, and (3) contact NexCart Support. Approved claims dispatch replacements within 3 business days after verification."
        ),
    },
    {
        "doc_key": "pricing_bulk_offers",
        "title": "Pricing, Discounts & Bulk Orders",
        "section": "Price Match, Promo Codes & Corporate Orders",
        "metadata": {"topic": "pricing", "effective": "2026-01-01"},
        "content": (
            "All NexCart catalog prices are live INR prices locked at the moment of checkout; NexCart does not currently offer post-purchase price matching or third-party coupon stacking. "
            "Free Standard Shipping activates automatically on any cart total of ₹999 or higher—no promo code is required. "
            "For corporate team kits or bulk quantities exceeding 20 units per SKU (the standard per-order cart limit), contact NexCart Support for a custom quote."
        ),
    },
    {
        "doc_key": "gifting_notes",
        "title": "Gifting & Special Deliveries",
        "section": "Gift Packaging & Price-Free Slips",
        "metadata": {"topic": "gifting", "effective": "2026-01-01"},
        "content": (
            "Sending a gift from NexCart? Add the recipient's street address as a new shipping address inside your Account Addresses page before checkout. "
            "Dedicated gift-wrapping boxes and custom printed greeting cards are not currently offered during online checkout, though outer parcels ship cleanly in plain protective cartons and digital invoices stay strictly inside your account."
        ),
    },
    {
        "doc_key": "account_data_deletion",
        "title": "Account Security & AI Privacy",
        "section": "Chat History, Data Export & Account Deletion",
        "metadata": {"topic": "privacy", "effective": "2026-01-01"},
        "content": (
            "Signed-in shoppers can view or permanently delete any of their past AI Assistant conversations directly from the conversation history sidebar or API. "
            "NexCart never shares your order history, addresses, or chat logs with other users. "
            "To request a personal data export or permanent account deletion (while retaining statutory invoice records where required), submit a request through your verified account email to support@nexcart.ai."
        ),
    },
    {
        "doc_key": "support_channels",
        "title": "Customer Support & Contact",
        "section": "Support Hours & Response SLA",
        "metadata": {"topic": "support", "effective": "2026-01-01"},
        "content": (
            "For instant product help, budget bundles, order tracking, pending-order cancellations, and policy questions, use the NexCart AI Assistant 24/7. "
            "Human email support at support@nexcart.ai operates Monday to Saturday, 9:00 AM to 7:00 PM IST, with a typical first response time under 4 business hours for order or warranty issues and under 24 hours for general inquiries."
        ),
    },
    {
        "doc_key": "care_audio_bluetooth",
        "title": "Product Care, Ergonomics & Audio Guide",
        "section": "Bluetooth Pairing, ANC Fit & Sweat Care",
        "metadata": {"topic": "care", "effective": "2026-01-01"},
        "content": (
            "For optimal active noise cancellation (ANC) on over-ear headphones and in-ear earbuds, choose ear tips or cushion positions that create a snug passive seal before turning ANC on. "
            "If Bluetooth multipoint audio stutters between laptop and phone, disconnect unused background devices and reset pairing mode. Wipe IPX-rated gym earbuds dry after workouts before returning them to the USB-C charging case to protect contact pins."
        ),
    },
    {
        "doc_key": "care_chargers_monitors",
        "title": "Product Care, Ergonomics & Audio Guide",
        "section": "USB-C PD Wattage & Multi-Device Charging",
        "metadata": {"topic": "care", "effective": "2026-01-01"},
        "content": (
            "When charging laptops, tablets, and phones simultaneously from a high-wattage USB-C PD adapter, power is shared dynamically across ports—connect your laptop to the highest-wattage USB-C1 port for full charging speed. "
            "Always pair high-wattage chargers and external NVMe SSDs with E-marked 100W USB-C cables or the bundled data cable for stable transfer speeds and thermal safety."
        ),
    },
    {
        "doc_key": "care_footwear_appliances",
        "title": "Product Care, Ergonomics & Audio Guide",
        "section": "Footwear, Sports Gear & Home Appliance Care",
        "metadata": {"topic": "care", "effective": "2026-01-01"},
        "content": (
            "Air-dry carbon-plated running shoes and knit cleats at room temperature after wet runs—avoid washing machines or direct heat dryers that degrade midsole foam. "
            "Wipe exercise mats gently with mild diluted soap and air dry flat. For HEPA air purifiers, replace filter cartridges every 6 to 12 months depending on indoor dust, and descale induction/kettle appliances periodically with warm citric water."
        ),
    },
]
