/*
 * klabsample - minimal WDM driver used to validate the KLab chain end to end.
 *   \\.\KLabSample
 *   IOCTL_KLAB_PING      : returns "pong from kernel" (pass case)
 *   IOCTL_KLAB_BUGCHECK  : KeBugCheckEx(0xDEAD) (controlled BSOD, readable analysis)
 *   IOCTL_KLAB_NULLDEREF : null pointer dereference (realistic bug)
 * DbgPrint everywhere -> visible in `lab kd-log` when the kd broker is running.
 */
#include <ntddk.h>

#define KLAB_DEVICE  L"\\Device\\KLabSample"
#define KLAB_LINK    L"\\DosDevices\\KLabSample"
#define IOCTL_KLAB_PING      CTL_CODE(0x8000, 0x800, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_KLAB_BUGCHECK  CTL_CODE(0x8000, 0x801, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_KLAB_NULLDEREF CTL_CODE(0x8000, 0x802, METHOD_BUFFERED, FILE_ANY_ACCESS)

DRIVER_UNLOAD KlabUnload;
_Dispatch_type_(IRP_MJ_CREATE) _Dispatch_type_(IRP_MJ_CLOSE) DRIVER_DISPATCH KlabCreateClose;
_Dispatch_type_(IRP_MJ_DEVICE_CONTROL) DRIVER_DISPATCH KlabIoctl;

static volatile LONG* g_null = NULL;

NTSTATUS KlabCreateClose(PDEVICE_OBJECT dev, PIRP irp)
{
    UNREFERENCED_PARAMETER(dev);
    irp->IoStatus.Status = STATUS_SUCCESS;
    irp->IoStatus.Information = 0;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return STATUS_SUCCESS;
}

static NTSTATUS KlabTriggerNullDeref(void)
{
    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "[klabsample] null deref incoming\n");
    *g_null = 0x41414141;   /* deliberate bug: 0x50 PAGE_FAULT_IN_NONPAGED_AREA */
    return STATUS_SUCCESS;
}

NTSTATUS KlabIoctl(PDEVICE_OBJECT dev, PIRP irp)
{
    static const char pong[] = "pong from kernel";
    PIO_STACK_LOCATION sp = IoGetCurrentIrpStackLocation(irp);
    ULONG code = sp->Parameters.DeviceIoControl.IoControlCode;
    ULONG outLen = sp->Parameters.DeviceIoControl.OutputBufferLength;
    NTSTATUS st = STATUS_SUCCESS;
    ULONG_PTR info = 0;
    UNREFERENCED_PARAMETER(dev);

    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "[klabsample] ioctl 0x%08X\n", code);
    switch (code) {
    case IOCTL_KLAB_PING:
        if (outLen < sizeof(pong)) { st = STATUS_BUFFER_TOO_SMALL; break; }
        RtlCopyMemory(irp->AssociatedIrp.SystemBuffer, pong, sizeof(pong));
        info = sizeof(pong);
        break;
    case IOCTL_KLAB_BUGCHECK:
        KeBugCheckEx(0xDEAD, 0x4B4C4142 /* 'KLAB' */, 1, 2, 3);
    case IOCTL_KLAB_NULLDEREF:
        st = KlabTriggerNullDeref();
        break;
    default:
        st = STATUS_INVALID_DEVICE_REQUEST;
    }
    irp->IoStatus.Status = st;
    irp->IoStatus.Information = info;
    IoCompleteRequest(irp, IO_NO_INCREMENT);
    return st;
}

VOID KlabUnload(PDRIVER_OBJECT drv)
{
    UNICODE_STRING link = RTL_CONSTANT_STRING(KLAB_LINK);
    IoDeleteSymbolicLink(&link);
    if (drv->DeviceObject) IoDeleteDevice(drv->DeviceObject);
    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "[klabsample] unloaded\n");
}

NTSTATUS DriverEntry(PDRIVER_OBJECT drv, PUNICODE_STRING reg)
{
    UNICODE_STRING name = RTL_CONSTANT_STRING(KLAB_DEVICE);
    UNICODE_STRING link = RTL_CONSTANT_STRING(KLAB_LINK);
    PDEVICE_OBJECT dev = NULL;
    NTSTATUS st;
    UNREFERENCED_PARAMETER(reg);

    st = IoCreateDevice(drv, 0, &name, FILE_DEVICE_UNKNOWN, FILE_DEVICE_SECURE_OPEN, FALSE, &dev);
    if (!NT_SUCCESS(st)) return st;
    st = IoCreateSymbolicLink(&link, &name);
    if (!NT_SUCCESS(st)) { IoDeleteDevice(dev); return st; }

    drv->MajorFunction[IRP_MJ_CREATE] = KlabCreateClose;
    drv->MajorFunction[IRP_MJ_CLOSE] = KlabCreateClose;
    drv->MajorFunction[IRP_MJ_DEVICE_CONTROL] = KlabIoctl;
    drv->DriverUnload = KlabUnload;
    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "[klabsample] loaded\n");
    return STATUS_SUCCESS;
}
