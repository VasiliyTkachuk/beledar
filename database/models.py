"""Platform database models with multi-tenancy support."""
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, BigInteger, Boolean, DateTime, Text, JSON, Enum as SQLEnum, ForeignKey, Float, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from database.engine import Base


# ============= ENUMS =============

class BusinessOwnerRole(str, enum.Enum):
    """Business owner roles."""
    OWNER = "owner"
    ADMIN = "admin"
    MANAGER = "manager"


class SubscriptionPlan(str, enum.Enum):
    """Subscription plans."""
    FREE = "free"
    BASIC = "basic"
    PREMIUM = "premium"
    ENTERPRISE = "enterprise"


class SubscriptionStatus(str, enum.Enum):
    """Subscription statuses."""
    TRIAL = "trial"
    ACTIVE = "active"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BusinessStatus(str, enum.Enum):
    """Business statuses."""
    SETUP = "setup"  # Initial setup
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class AppointmentStatus(str, enum.Enum):
    """Appointment statuses."""
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class OrderStatus(str, enum.Enum):
    """Order statuses."""
    PENDING = "pending"
    PAID = "paid"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class ServiceType(str, enum.Enum):
    """Service types."""
    SCHEDULED = "scheduled"  # With time selection (salon, massage, training)
    ON_DEMAND = "on_demand"  # Request-based, no time (custom orders, consulting)
    INSTANT = "instant"      # Instant confirmation (digital services)


class FeedbackType(str, enum.Enum):
    """Feedback user type."""
    OWNER = "owner"          # From business owner
    CLIENT = "client"        # From client (end user)
    VISITOR = "visitor"      # From visitor (no business context)


# ============= PLATFORM USERS (Business Owners) =============

class BusinessOwner(Base):
    """Business owner (platform user)."""
    __tablename__ = "business_owners"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[BusinessOwnerRole] = mapped_column(SQLEnum(BusinessOwnerRole), default=BusinessOwnerRole.OWNER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    businesses: Mapped[list["Business"]] = relationship("Business", back_populates="owner")


# ============= BUSINESSES =============

class Business(Base):
    """Business (created bot instance)."""
    __tablename__ = "businesses"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("business_owners.id"), nullable=False)
    
    # Business info
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)  # for deep link
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Contact info
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Branding
    logo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    welcome_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    images: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # {"photo_ids": ["file_id1", "file_id2", ...]}
    
    # Settings
    settings: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    working_hours: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # {mon: {start: "09:00", end: "18:00"}, ...}
    
    # Status
    status: Mapped[BusinessStatus] = mapped_column(SQLEnum(BusinessStatus), default=BusinessStatus.SETUP)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    owner: Mapped["BusinessOwner"] = relationship("BusinessOwner", back_populates="businesses")
    services: Mapped[list["Service"]] = relationship("Service", back_populates="business", cascade="all, delete-orphan")
    employees: Mapped[list["Employee"]] = relationship("Employee", back_populates="business", cascade="all, delete-orphan")
    products: Mapped[list["Product"]] = relationship("Product", back_populates="business", cascade="all, delete-orphan")
    end_users: Mapped[list["EndUser"]] = relationship("EndUser", back_populates="business", cascade="all, delete-orphan")
    appointments: Mapped[list["Appointment"]] = relationship("Appointment", back_populates="business", cascade="all, delete-orphan")
    orders: Mapped[list["Order"]] = relationship("Order", back_populates="business", cascade="all, delete-orphan")
    subscription: Mapped[Optional["Subscription"]] = relationship("Subscription", back_populates="business", uselist=False)
    feedbacks: Mapped[list["Feedback"]] = relationship("Feedback", back_populates="business", cascade="all, delete-orphan")
    notifications: Mapped[list["Notification"]] = relationship("Notification", back_populates="business", cascade="all, delete-orphan")


# ============= END USERS (Clients of Business) =============

class EndUser(Base):
    """End user (client of a specific business)."""
    __tablename__ = "end_users"
    __table_args__ = (
        UniqueConstraint('business_id', 'telegram_id', name='uq_business_telegram'),
    )
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    is_subscribed: Mapped[bool] = mapped_column(Boolean, default=True)  # User subscription to business updates
    last_viewed_by_owner: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)  # When owner last viewed this client
    subscribed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)  # When user subscribed to business
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="end_users")
    appointments: Mapped[list["Appointment"]] = relationship("Appointment", back_populates="end_user")
    orders: Mapped[list["Order"]] = relationship("Order", back_populates="end_user")


# ============= SUBSCRIPTIONS =============

class Subscription(Base):
    """Business subscription."""
    __tablename__ = "subscriptions"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, unique=True)
    
    plan: Mapped[SubscriptionPlan] = mapped_column(SQLEnum(SubscriptionPlan), default=SubscriptionPlan.FREE)
    status: Mapped[SubscriptionStatus] = mapped_column(SQLEnum(SubscriptionStatus), default=SubscriptionStatus.TRIAL)
    
    # Pricing
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    
    # Payment integration
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Dates
    trial_end: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    current_period_end: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="subscription")


# ============= EMPLOYEES =============

class Employee(Base):
    """Employee/Worker/Master in a business."""
    __tablename__ = "employees"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Bio, specialization
    photo_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Telegram photo file_id
    
    # Settings
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    
    # Working hours (optional, overrides business hours if set)
    working_hours: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="employees")
    services: Mapped[list["Service"]] = relationship("Service", secondary="employee_services", back_populates="employees")
    appointments: Mapped[list["Appointment"]] = relationship("Appointment", back_populates="employee")


# Many-to-many relationship between employees and services
class EmployeeService(Base):
    """Association table for Employee-Service many-to-many relationship."""
    __tablename__ = "employee_services"
    
    employee_id: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    service_id: Mapped[int] = mapped_column(Integer, ForeignKey("services.id", ondelete="CASCADE"), primary_key=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ============= SERVICES =============

class Service(Base):
    """Service offered by business."""
    __tablename__ = "services"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Service type - determines booking flow
    service_type: Mapped[ServiceType] = mapped_column(SQLEnum(ServiceType), default=ServiceType.SCHEDULED)
    
    # Duration (required only for SCHEDULED type)
    duration: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, comment="Duration in minutes (for scheduled services)")
    
    # Delivery time (optional, for ON_DEMAND type)
    delivery_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, comment="Delivery time in days (for on-demand services)")
    
    price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    
    # Settings
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    max_clients: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # Max clients per slot
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="services")
    employees: Mapped[list["Employee"]] = relationship("Employee", secondary="employee_services", back_populates="services")
    appointments: Mapped[list["Appointment"]] = relationship("Appointment", back_populates="service")


# ============= APPOINTMENTS =============

class Appointment(Base):
    """Appointment booking."""
    __tablename__ = "appointments"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    end_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("end_users.id"), nullable=False)
    service_id: Mapped[int] = mapped_column(Integer, ForeignKey("services.id"), nullable=False)
    employee_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("employees.id"), nullable=True, index=True)  # Optional for backward compatibility
    
    appointment_date: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    status: Mapped[AppointmentStatus] = mapped_column(SQLEnum(AppointmentStatus), default=AppointmentStatus.PENDING)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Notifications
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmation_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="appointments")
    end_user: Mapped["EndUser"] = relationship("EndUser", back_populates="appointments")
    service: Mapped["Service"] = relationship("Service", back_populates="appointments")
    employee: Mapped[Optional["Employee"]] = relationship("Employee", back_populates="appointments")


# ============= PRODUCTS =============

class Product(Base):
    """Product for shop."""
    __tablename__ = "products"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    stock: Mapped[int] = mapped_column(Integer, default=0)
    
    # Media
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Legacy field
    photo_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Telegram file_id
    
    # Categorization
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    tags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    
    # Additional info
    characteristics: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # Custom characteristics
    sku: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # Stock Keeping Unit
    
    # Settings
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="products")
    order_items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="product")


# ============= ORDERS =============

class Order(Base):
    """Order."""
    __tablename__ = "orders"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    end_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("end_users.id"), nullable=False)
    
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    status: Mapped[OrderStatus] = mapped_column(SQLEnum(OrderStatus), default=OrderStatus.PENDING)
    
    # Payment
    payment_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    payment_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Delivery
    shipping_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    delivery_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    tracking_number: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="orders")
    end_user: Mapped["EndUser"] = relationship("EndUser", back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    """Order item."""
    __tablename__ = "order_items"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(Integer, ForeignKey("products.id"), nullable=False)
    
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)  # Price at time of order
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    
    # Relationships
    order: Mapped["Order"] = relationship("Order", back_populates="items")
    product: Mapped["Product"] = relationship("Product", back_populates="order_items")


# ============= BOT TEMPLATES =============

class BotTemplate(Base):
    """Pre-made bot templates."""
    __tablename__ = "bot_templates"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Template data
    default_services: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    default_settings: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    welcome_message_template: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Display
    icon: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    preview_image: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ============= FEEDBACK =============

class Feedback(Base):
    """User feedback and reviews."""
    __tablename__ = "feedbacks"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    # User info
    user_telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    user_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    user_username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    user_type: Mapped[FeedbackType] = mapped_column(SQLEnum(FeedbackType), nullable=False, default=FeedbackType.VISITOR)
    
    # Business context (if from client)
    business_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    
    # Feedback content
    message: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1-5 stars
    
    # Admin management
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    admin_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationship
    business: Mapped[Optional["Business"]] = relationship("Business", back_populates="feedbacks")


# ============= NOTIFICATIONS =============

class Notification(Base):
    """Notification/announcement for business clients."""
    __tablename__ = "notifications"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    
    # Content
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Media
    photo_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Sending info
    is_sent: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    recipients_count: Mapped[int] = mapped_column(Integer, default=0)  # How many clients received it
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="notifications")


# ============= AI REQUESTS =============

class AIRequest(Base):
    """AI assistant request history."""
    __tablename__ = "ai_requests"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id"), nullable=False, index=True)
    
    # Request data
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Usage tracking
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    model: Mapped[str] = mapped_column(String(50), default="deepseek-chat")
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    business: Mapped["Business"] = relationship("Business", backref="ai_requests")
