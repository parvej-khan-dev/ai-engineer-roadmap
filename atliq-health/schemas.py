from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PatientPlan = Literal["standard", "premium"]
AppointmentStatus = Literal["scheduled", "completed", "cancelled", "no_show"]


class _BaseSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


# --- Doctors ---


class DoctorBase(_BaseSchema):
    name: str = Field(min_length=1, max_length=100)
    specialty: str = Field(min_length=1, max_length=100)
    fee: int = Field(ge=0)


class DoctorCreate(DoctorBase):
    pass


class DoctorUpdate(DoctorBase):
    pass


class DoctorPatch(_BaseSchema):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    specialty: str | None = Field(default=None, min_length=1, max_length=100)
    fee: int | None = Field(default=None, ge=0)


class DoctorResponse(DoctorBase):
    doctor_id: str


# --- Patients ---


class PatientBase(_BaseSchema):
    name: str = Field(min_length=1, max_length=100)
    plan: PatientPlan
    city: str = Field(min_length=1, max_length=100)


class PatientCreate(PatientBase):
    pass


class PatientUpdate(PatientBase):
    pass


class PatientPatch(_BaseSchema):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    plan: PatientPlan | None = None
    city: str | None = Field(default=None, min_length=1, max_length=100)


class PatientResponse(PatientBase):
    patient_id: str


# --- Appointments ---


class AppointmentBase(_BaseSchema):
    patient_id: str = Field(min_length=1, max_length=20)
    doctor_id: str = Field(min_length=1, max_length=20)
    appointment_date: date
    fee: int = Field(ge=0)
    status: AppointmentStatus = "scheduled"


class AppointmentCreate(AppointmentBase):
    pass


class AppointmentUpdate(AppointmentBase):
    pass


class AppointmentPatch(_BaseSchema):
    patient_id: str | None = Field(default=None, min_length=1, max_length=20)
    doctor_id: str | None = Field(default=None, min_length=1, max_length=20)
    appointment_date: date | None = None
    fee: int | None = Field(default=None, ge=0)
    status: AppointmentStatus | None = None


class AppointmentResponse(AppointmentBase):
    appointment_id: str


# --- Reports ---


class AppointmentsByDayItem(BaseModel):
    appointment_date: date
    total_appointments: int
    scheduled: int
    completed: int
    cancelled: int
    no_show: int
    completed_revenue: int


class BusiestDoctorItem(BaseModel):
    doctor_id: str
    name: str
    specialty: str
    total_appointments: int
    completed: int
    scheduled: int
    cancelled: int
    no_show: int
    completed_revenue: int
    no_show_rate: float


class NoShowAppointmentItem(BaseModel):
    appointment_id: str
    appointment_date: date
    patient_id: str
    patient_name: str
    doctor_id: str
    doctor_name: str
    specialty: str
    fee: int


class NoShowReportResponse(BaseModel):
    total_appointments: int
    no_show_count: int
    no_show_rate: float
    lost_fee_total: int
    appointments: list[NoShowAppointmentItem]
