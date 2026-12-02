#!/bin/sh

echo "Start mcu_update.sh"

#if [ -f /root/klipper.bin ]
if [ -f /home/sovol/extra_mcu.bin ]
then
	# Watting for mcu reset
	ready=0
	cnt=1
	while [ $cnt -le 10 ]
	do
		if [ -c /dev/serial/by-id/usb-Klipper_* ]
		then
			echo "Find /dev/serial/by-id/usb-Klipper_* in loop $cnt, which means mcu has still not reset..."
			sleep 0.5
		else
			echo "No Klipper MCU exist in loop $cnt, then goto stop klipper"
			ready=1
			break
		fi
		cnt=$(($cnt+1))
	done
    # ready=1
	if [ $ready -eq 1 ]
	then
		systemctl stop klipper.service
		echo "Stop klipper.service"
	else
		echo "ERROR: mcu is always being a Klipper MCU..."
		result=2
		exit $result
	fi

	check whether a bootloader device exists
	exist=0
	cnt=1
	while [ $cnt -le 10 ]
	do
		if [ -c /dev/serial/by-id/usb-STMicroelectronics_STM32_Virtual_ComPort* ]
		then
			echo "Find /dev/serial/by-id/usb-STMicroelectronics_STM32_Virtual_ComPort* in loop $cnt"
			exist=1
			break
		else
			echo "Warning: Can't find /dev/serial/by-id/usb-STMicroelectronics_STM32_Virtual_ComPort* in loop $cnt..."
			sleep 1
		fi
		cnt=$(($cnt+1))
	done
    # exist=1
	if [ $exist -eq 1 ]
	then
		# update
		ACM=$(ls /dev/ttyACM* | xargs -n1 basename)
		/root/hid-flash /home/sovol/extra_mcu.bin $ACM
		# /root/hid-flash /home/sovol/klipper.bin ttyS1
		cmd=$?
		if [ $cmd -eq 0 ]
		then
			result=0
		else
			echo "ERROR: hid-flash failed($cmd)..."
			result=$((3+$cmd))
		fi
	else
		echo "ERROR: no ACM-CDC device..."
		result=2
	fi

	systemctl start klipper.service
	exit $result
else
	echo "ERROR: no firmware..."
	exit 1
fi