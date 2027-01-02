from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("care", "0002_booking_status_staff_token"),
    ]

    operations = [
        migrations.AddField(
            model_name="booking",
            name="staff_lat",
            field=models.DecimalField(decimal_places=6, default=0, max_digits=9, verbose_name="服务人员位置-纬度"),
        ),
        migrations.AddField(
            model_name="booking",
            name="staff_lng",
            field=models.DecimalField(decimal_places=6, default=0, max_digits=9, verbose_name="服务人员位置-经度"),
        ),
        migrations.AddField(
            model_name="booking",
            name="staff_loc_time",
            field=models.PositiveIntegerField(default=0, verbose_name="服务人员位置上报时间"),
        ),
    ]