$p="$PSScriptRoot\hardware_project"
$gcc=rg --files C:\ST -g arm-none-eabi-gcc.exe | Select -First 1
New-Item -ItemType Directory -Force "$p\build_uart" | Out-Null
$flags=@('-mcpu=cortex-m4','-mthumb','-mfpu=fpv4-sp-d16','-mfloat-abi=hard','-DUSE_HAL_DRIVER','-DSTM32F411xE',"-I$p\Core\Inc","-I$p\Drivers\STM32F4xx_HAL_Driver\Inc","-I$p\Drivers\CMSIS\Device\ST\STM32F4xx\Include","-I$p\Drivers\CMSIS\Include",'-ffunction-sections','-fdata-sections','-O0','-g3','-Wall','--specs=nano.specs')
$files=@(Get-ChildItem "$p\Core\Src\*.c";Get-ChildItem "$p\Drivers\STM32F4xx_HAL_Driver\Src\*.c";Get-ChildItem "$p\Core\Startup\*.s")
$objs=@()
foreach($file in $files){$obj="$p\build_uart\$($file.BaseName).o"; & $gcc @flags -c $file.FullName -o $obj; if($LASTEXITCODE){exit $LASTEXITCODE}; $objs+=$obj}
& $gcc @flags @objs "-T$p\STM32F411CEUX_FLASH.ld" '--specs=nosys.specs' '-Wl,--gc-sections' '-Wl,--start-group' -lc -lm '-Wl,--end-group' -o "$p\build_uart\chess_uart.elf"
