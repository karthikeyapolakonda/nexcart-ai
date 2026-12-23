# Backend Roadmap Notes

The frontend redesign preserves the current FastAPI API contract. These items were deliberately not faked in the UI because they require backend support:

- Real Razorpay/payment gateway execution.
- Product image galleries beyond the single `image_url` field.
- Product reviews, ratings, wishlists, coupons, and promotions.
- Category rename/edit because the category API exposes create, list, and delete only.
- Default shipping address because the address model has no `is_default` flag.
- User display name, avatar, or phone number because those fields are not in the user/address schemas.
- Server-side admin order pagination and date-range filtering.
- Payment timestamps in the payment history response.
