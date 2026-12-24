/*
 * hmos log-capture init.
 *
 * The K30 Pro has no UART and the 4.19 kernel we boot has no DRM/fbcon, so a
 * failed bring-up leaves no trace at all.  This init runs before anything else
 * in the ramdisk, waits for userdata to appear, mounts it, drops the kernel log
 * ring buffer into /data/hmos-boot.log, then powers the phone off.
 * The log can then be pulled from Android with plain adb.
 *
 * Built static for aarch64, wired into a newc cpio ramdisk.
 */

#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/reboot.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#define LOG_PATH "/mnt/hmos-boot.log"

static void say(const char *msg)
{
    int fd = open("/dev/kmsg", O_WRONLY);
    if (fd >= 0) {
        dprintf(fd, "hmos-init: %s\n", msg);
        close(fd);
    }
}

static int do_mount(const char *src, const char *tgt, const char *fstype,
                    unsigned long flags, const char *data)
{
    if (mount(src, tgt, fstype, flags, data) == 0)
        return 0;
    return -1;
}

static int wait_for(const char *path, int seconds)
{
    for (int i = 0; i < seconds * 10; i++) {
        if (access(path, F_OK) == 0)
            return 1;
        usleep(100000);
    }
    return 0;
}

static void dump(const char *tag, const char *src, FILE *out)
{
    char buf[8192];
    int fd = open(src, O_RDONLY);
    if (fd < 0) {
        fprintf(out, "=== %s: cannot open %s ===\n", tag, src);
        return;
    }
    fprintf(out, "=== %s (%s) ===\n", tag, src);
    fflush(out);
    for (;;) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n <= 0)
            break;
        fwrite(buf, 1, (size_t)n, out);
        fflush(out);
    }
    close(fd);
    fprintf(out, "\n=== end %s ===\n", tag);
}

int main(void)
{
    mkdir("/proc", 0555);
    mkdir("/sys", 0555);
    mkdir("/dev", 0755);
    mkdir("/mnt", 0755);
    do_mount("proc", "/proc", "proc", 0, NULL);
    do_mount("sysfs", "/sys", "sysfs", 0, NULL);
    do_mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    do_mount("devpts", "/dev/pts", "devpts", 0, NULL);

    say("ramdisk init up");

    /* userdata is sda34 on lmi; UFS probe can still be running */
    int have = wait_for("/dev/sda34", 25);
    if (!have)
        have = wait_for("/dev/block/sda34", 5);

    FILE *out = fopen(LOG_PATH, "w");
    if (!out)
        out = fopen("/dev/kmsg", "w");
    if (!out)
        for (;;)
            sleep(3600);

    fprintf(out, "hmos boot capture: userdata %s\n", have ? "found" : "MISSING");
    if (have) {
        const char *dev = access("/dev/sda34", F_OK) == 0 ? "/dev/sda34"
                                                          : "/dev/block/sda34";
        if (do_mount(dev, "/mnt", "f2fs", MS_RDONLY, NULL) != 0)
            do_mount(dev, "/mnt", "f2fs", 0, NULL);
        out = freopen("/mnt/hmos-boot.log", "w", out);
        if (!out)
            out = fopen("/dev/kmsg", "w");
        fprintf(out, "hmos boot capture: userdata mount at %s\n",
                access("/mnt/lost+found", F_OK) == 0 ? "ok" : "unverified");
    }

    dump("cmdline", "/proc/cmdline", out);
    dump("kmsg", "/dev/kmsg", out);
    dump("iomem", "/proc/iomem", out);
    dump("partitions", "/proc/partitions", out);
    dump("interrupts", "/proc/interrupts", out);
    fprintf(out, "\ncapture done, powering off\n");
    fclose(out);

    sync();
    umount("/mnt");
    sync();
    reboot(LINUX_REBOOT_CMD_POWER_OFF);
    for (;;)
        sleep(3600);
    return 0;
}
