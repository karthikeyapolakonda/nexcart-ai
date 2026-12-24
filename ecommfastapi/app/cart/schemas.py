from pydantic import BaseModel, Field

class CartItemBase(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=20)

class CartItemCreate(CartItemBase):
    pass

class CartItemOut(BaseModel):
    id: int
    user_id: int
    product_id: int
    product_title: str
    quantity: int
    price: float
    total: float
    model_config = {
        "from_attributes": True
    }

class CartSummary(BaseModel):
    items: list[CartItemOut]
    total_quantity: int
    total_price: float